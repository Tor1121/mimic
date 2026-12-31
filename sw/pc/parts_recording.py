#!/usr/bin/env python3
"""Judge a logic analyser recording of a part (docs/parts-evening.md).

    py sw/pc/parts_recording.py can can.sr

The recording is a sigrok session, saved by PulseView. sigrok's own decoders
read the wires. They were written by other people and know nothing of this
chip. This script only compares what they read with what has to be there:
the check bytes of the sensor, the acknowledgement of the CAN adapter, the
registers that the laptop asked for.

It says PASS or FAIL and prints the SHA-256 of the file. Wires:

    ds18b20   D0 the sensor's wire (header 13)
    remote    D0 the receiver's output (header 24)
    can       D0 CAN transmit (header 17), D1 CAN receive (header 18)
    modbus    D0 DI (header 15), D1 RO (header 16), D2 enable (header 5)
"""
import argparse
import configparser
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import zipfile


class Wrong(Exception):
    """What the recording does not show."""


def need(condition, reason):
    if not condition:
        raise Wrong(reason)


class Recording:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        meta = configparser.ConfigParser(interpolation=None)
        try:
            with zipfile.ZipFile(self.path) as archive:
                meta.read_string(archive.read("metadata").decode())
        except (OSError, KeyError, zipfile.BadZipFile) as error:
            raise Wrong("this is no sigrok session (%s)" % error) from None
        device = meta["device 1"]
        self.names = {}                                 # wire number: its name in the file, 0 or D0
        for k in range(8):
            name = device.get("probe%d" % (k + 1))
            if name:
                need(name.upper().lstrip("D") == str(k), "wire %d is called %s: keep the names D0 to D7" % (k, name))
                self.names[k] = name

    def sigrok(self, *arguments):
        """Lines of (first sample, last sample, text)."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}   # sigrok has its own Python
        run = subprocess.run(["sigrok-cli", "-i", str(self.path), *arguments], capture_output=True, env=env)
        errors = run.stderr.decode(errors="replace")
        need(run.returncode == 0 and "Traceback" not in errors, "sigrok-cli: " + (errors.strip() or "no reason given"))
        return run.stdout

    def decode(self, decoders, annotations):
        text = self.sigrok("-P", decoders, "-A", annotations, "--protocol-decoder-samplenum").decode(errors="replace")
        lines = re.findall(r"^(\d+)-(\d+) [\w-]+: (.*?)\r?$", text, re.M)
        return sorted((int(a), int(b), what) for a, b, what in lines)

    def wire(self, number):
        need(number in self.names, "wire D%d is not in the recording" % number)
        return self.names[number]

    def level(self, number, sample):
        """What a wire was at one sample."""
        if not hasattr(self, "raw"):
            self.raw = self.sigrok("-O", "binary")
        return (self.raw[sample] >> sorted(self.names).index(number)) & 1


# ---- DS18B20 ---------------------------------------------------------------------

def crc8(data):
    crc = 0
    for byte in data:
        for k in range(8):
            crc = crc >> 1 ^ (0x8C if (crc ^ byte >> k) & 1 else 0)
    return crc


def ds18b20(rec):
    """Two readers, Mimic and the Pico, get the same temperature from the
    sensor, and the Pico's search finds the sensor and Mimic beside it."""
    lines = [what for _, _, what in rec.decode("onewire_link:owr=%s,onewire_network" % rec.wire(0), "onewire_network")]
    need("Reset/presence: true" in lines, "nobody answers a reset")
    talks = " | ".join(lines).split("Reset/presence: ")
    values, found = [], []
    for talk in talks:
        code = re.search(r"ROM: 0x([0-9a-f]{16})", talk)
        rom = bytes.fromhex(code[1])[::-1] if code else None
        if rom:
            need(crc8(rom) == 0, "a serial number with a wrong check byte: %s" % rom.hex(" "))
        if "'Search ROM'" in talk and rom:
            found.append(rom)
        data = bytes(int(b, 16) for b in re.findall(r"Data: 0x([0-9a-f]{2})", talk))
        if data[:1] == b"\xbe" and len(data) >= 10:
            pad = data[1:10]
            need(crc8(pad) == 0, "a temperature with a wrong check byte: %s" % pad.hex(" "))
            need(any(pad), "nine zeros in place of a temperature")
            values.append(int.from_bytes(pad[:2], "little", signed=True) / 16)
    need(len(values) >= 2, "%d readings of the temperature, there have to be two: Mimic's and the Pico's" % len(values))
    need(len(set(values)) == 1, "the two readings differ: %s" % values)
    need(5 <= values[0] <= 45, "%.2f C is no room temperature" % values[0])
    families = sorted({rom[0] for rom in found})
    need(families == [0x01, 0x28] and len(set(found)) == 2,
         "the search found %s, not one sensor and Mimic" % (", ".join(sorted({r.hex(" ") for r in found})) or "nobody"))
    return "%d readings of %.4f C with right check bytes, the search found Mimic and the sensor" % (len(values), values[0])


# ---- a remote control --------------------------------------------------------------

def remote(rec, keys=5):
    lines = [what for _, _, what in rec.decode("ir_nec:ir=%s" % rec.wire(0), "ir_nec=cmd:cmd-inv")]
    seen, damaged = [], 0
    for command, opposite in zip(lines, lines[1:]):
        a = re.fullmatch(r"Command: 0x([0-9A-F]{2})", command)
        b = re.fullmatch(r"Command#: 0x([0-9A-F]{2})", opposite)
        if a and b:
            if int(a[1], 16) ^ int(b[1], 16) != 255:
                damaged += 1
            elif a[1] not in seen:
                seen.append(a[1])
    need(len(seen) >= keys, "%d different keys, there have to be %d" % (len(seen), keys))
    need(damaged <= 1, "%d damaged frames" % damaged)
    return "keys %s" % " ".join(seen)


# ---- CAN -----------------------------------------------------------------------------

def can(rec, frames=20, bitrate=125000):
    """Every frame of Mimic is acknowledged by somebody else, and every one
    is answered with all its data bits turned round."""
    lines = rec.decode("can:can_rx=%s:nominal_bitrate=%d" % (rec.wire(1), bitrate),
                       "can=sof:id:data:ack-slot:eof:warnings")
    heard = []
    for first, last, what in lines:
        if what == "Start of frame":
            heard.append([None, b"", None, False])
        elif not heard:
            continue
        elif what.startswith("Identifier: "):
            heard[-1][0] = int(re.search(r"0x([0-9a-f]+)", what)[1], 16)
        elif what.startswith("Data byte "):
            heard[-1][1] += bytes([int(what.split("0x")[1], 16)])
        elif what.startswith("ACK slot: "):
            helped = rec.level(0, (first + last) // 2) == 0
            heard[-1][2] = "nobody" if what != "ACK slot: ACK" else "Mimic" if helped else "the adapter"
        elif what == "End of frame":
            heard[-1][3] = True
        elif any(f[3] for f in heard):
            raise Wrong("sigrok warns at sample %d: %s" % (first, what))
        else:                                           # before the first whole frame: the parts are switched on
            heard.pop()
    good = 0
    for k in range(frames):
        data = bytes([k, 0x00, 0xFF, 0x55, 0xAA, 0x0F, k ^ 255, 0x80])
        ours = [n for n, f in enumerate(heard) if f == [0x100 + k, data, "the adapter", True]]
        said = [f for f in heard if f[0] == 0x100 + k]
        need(ours, "frame %d of Mimic: %s" % (k, "not in the recording" if not said else
                                             "acknowledged by %s, data %s" % (said[0][2], said[0][1].hex(" "))))
        answer = [0x200 + k, bytes(b ^ 255 for b in data), "Mimic", True]
        need(answer in heard[ours[0]:], "no right answer to frame %d that Mimic acknowledged" % k)
        good += 1
    return "%d frames from Mimic, each acknowledged by the adapter, and %d answers acknowledged by Mimic" % (good, good)


# ---- Modbus -----------------------------------------------------------------------------

def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = crc >> 1 ^ (0xA001 if crc & 1 else 0)
    return crc.to_bytes(2, "little")


FIXED = [0x1234, 0xABCD, 0x0000, 0xFFFF]


def modbus(rec, least=50, baud=9600):
    """The laptop's requests on RO, Mimic's answers on DI. A register reads
    back what the laptop wrote into it before."""
    talk = []
    for way, option in (("ask", "rx=%s" % rec.wire(1)), ("answer", "rx=%s" % rec.wire(0))):
        lines = rec.decode("uart:%s:baudrate=%d" % (option, baud), "uart=rx-data")
        talk += [(first, last, way, int(what, 16)) for first, last, what in lines]
    turns = []
    for first, last, way, byte in sorted(talk):
        if not turns or turns[-1][0] != way:
            turns.append([way, b"", first, last])
        turns[-1][1] += bytes([byte])
        turns[-1][3] = last
    registers, count = dict(enumerate(FIXED)), 0
    for (way, ask, _, _), (_, reply, first, last) in zip(turns, turns[1:]):
        if way != "ask":
            continue
        ask = ask[-8:]                                  # (a request that was asked again: the last one counts)
        need(len(ask) == 8 and ask[0] == 0x11 and crc16(ask[:6]) == ask[6:], "a damaged request: %s" % ask.hex(" "))
        need(crc16(reply[:-2]) == reply[-2:], "an answer with a wrong CRC: %s" % reply.hex(" "))
        need(rec.level(2, (first + last) // 2) == 1, "Mimic answers with its RS-485 driver off")
        at, value = int.from_bytes(ask[2:4], "big"), int.from_bytes(ask[4:6], "big")
        if ask[1] == 6:
            need(reply == ask, "a write that is not confirmed: %s" % reply.hex(" "))
            registers[at] = value
        else:
            need(ask[1] == 3, "function %d is not part of this test" % ask[1])
            want = b"".join(registers.get(at + k, 0).to_bytes(2, "big") for k in range(value))
            need(reply[:-2] == bytes([0x11, 3, 2 * value]) + want,
                 "registers from %d on: %s in place of %s" % (at, reply[3:-2].hex(" "), want.hex(" ")))
        count += 1
    need(count >= least, "%d answered requests, there have to be %d" % (count, least))
    need(registers.get(15) == 0x600D, "the laptop's own verdict is not in the recording")
    return "%d requests of the laptop, every answer right" % count


JUDGES = {"ds18b20": ds18b20, "remote": remote, "can": can, "modbus": modbus}


def verdict(name, path, log=print, **options):
    try:
        digest = hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
        said, ok = JUDGES[name](Recording(path), **options), True
    except Wrong as error:
        said, ok = str(error), False
    except FileNotFoundError as error:
        log("FAIL %s: %s" % (name, error))
        return False
    log("%s %s: %s" % ("PASS" if ok else "FAIL", name, said))
    log("sha256 %s %s" % (digest, pathlib.Path(path).name))
    return ok


def main():
    p = argparse.ArgumentParser(description="Judge a recording of a part with sigrok's decoders.")
    p.add_argument("test", choices=sorted(JUDGES))
    p.add_argument("recording", help="the .sr file that PulseView saved")
    a = p.parse_args()
    return 0 if verdict(a.test, a.recording) else 1


if __name__ == "__main__":
    sys.exit(main())
