# SPDX-License-Identifier: Apache-2.0
"""Program, enumerate and ask for a report on two complete packages."""
from argparse import ArgumentParser
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
from subprocess import PIPE, Popen

from clear import clear_at_power_on
from fast_spi import Streams
import mimic
from mimic import regs
from mimic.asm import assemble
from mimic.drivers.usb_device import Control, UsbDevice
from mimic.spi import SpiBus
from program import ADDRESS, CONFIG, DEVICE, arm


def require(condition, message):
    if not condition:
        raise ValueError(message)


class PackageHost(Streams):
    def store_write(self, addr, words, wide=False):
        if wide:
            words = [(word >> shift) & 65535 for word in words for shift in (0, 16)]
        super().store_write(addr, words)


class Pair:
    def __init__(self, process):
        self.proc = process
        self.now = 12
        self.commands = []
        self.locked = False
        require(self.proc.stdout.readline().split() == ["ready", str(self.now)], "No simulation")

    def ask(self, command, ticks):
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()
        fields = self.proc.stdout.readline().split()
        require(len(fields) == 2 and int(fields[1]) == self.now + ticks, "Clock accounting")
        self.now += ticks
        return fields[0]

    def idle(self, n):
        require(n >= 0 and self.ask(f"i {n}", n) == "-", "Idle interval")

    def until(self, when):
        self.idle(when-self.now)

    def transfer(self, which, ticks, data):
        require(which == "d" or (which == "h" and not self.locked), "Host still connected")
        require(ticks == (6 if data[0] & 128 else 8), "SPI rate")
        start = self.now
        tx = data.hex()
        rx = self.ask(f"{which} {ticks} {tx}", (8*len(data)+2)*ticks)
        require(len(rx) == len(tx), "Wrong number of SPI bits")
        self.commands.append([start, which, ticks, tx, rx])
        return bytes.fromhex(rx)

    def controller(self, which):
        bus = SpiBus(lambda tx: self.transfer(which, 8, tx), self.idle,
                     xfer_write=lambda tx: self.transfer(which, 6, tx))
        host = PackageHost(bus)
        require(bus.read(regs.SYSCFG) == 0, "SPI filter default")
        clear_at_power_on(host)
        return host


def configure(pair, poll_gap=0, preload=None):
    # Bring up the peripheral first. The port is its only connection to software.
    source = Path(mimic.__file__).resolve().parents[1]/"examples/usb_device.pio"
    peripheral = pair.controller("d")
    if preload is not None:
        preload(peripheral)
    dev = UsbDevice(peripheral, assemble(source.read_text()), dp=3, clk_hz=48000000,
                    full_speed=True, interrupt_in=1 if preload is None else None)
    service = Control(dev, {(1, 0): DEVICE, (2, 0): CONFIG})
    print(f"USB device ready at {pair.now}", flush=True)
    host = pair.controller("h")
    script = arm(host, network=preload is not None)
    pair.locked = True
    final = pair.commands[-1]
    require(final[1:4] == ["h", 6, "800f0f0000"], "Not a final synchronous enable")
    origin = pair.now
    print(f"USB host disconnected at {origin}", flush=True)
    events = []
    polls = 0
    # Advance on SPI clocks, even during reset. The driver sees no USB waveform.
    while pair.now < origin + 1380000:
        if poll_gap:
            pair.idle(poll_gap)
        event = service.poll()
        polls += 1
        if event and (not events or (event[0], events[-1][1]) != ("RESET", "RESET")):
            events.append([pair.now, event[0], event[1].hex() if len(event)>1 else ""])
            print(f"SPI at {pair.now-origin}: {events[-1][1:]}", flush=True)
        if service.configuration == 1 and dev.sent():
            break
    require(dev.addr == ADDRESS and service.configuration == 1 and dev.sent(),
            "Could not configure the device")
    # dev.sent() reflects transmission. Allow another 256 clocks for the USB ACK.
    pair.idle(256)
    request = pair.now
    print(f"Address {dev.addr}, configuration {service.configuration}, at {request-origin}", flush=True)
    require([event[1] for event in events] ==
            ["RESET", "SETUP", "OUT", "SETUP", "SETUP", "OUT", "SETUP"], "Control transfers")
    require([event[2] for event in events if event[1]=="SETUP"] ==
            [entry[1].hex() for entry in script.calls], "Requests read back through SPI")
    return peripheral, dev, script, dict(host_idle=origin, events=events, polls=polls, poll_gap=poll_gap)


def send_report(pair, report=None, poll_gap=0):
    _, dev, script, record = configure(pair, poll_gap)
    request = pair.now
    if report is None:
        report = bytes.fromhex(input("Enter eight report bytes in hex: "))
    require(len(report) == 8, "Need eight bytes")
    dev.interrupt.queue(report)
    published = pair.now
    pair.until(record["host_idle"] + (12+script.frame)*48000 + 7000)
    return dict(record, clocks=pair.now, chose=request, queued=published, report=report.hex())


def run(binary, output, exercise):
    require(__debug__, "Assertions disabled")
    output.mkdir()
    tape = output/"pins.bin"
    with Popen([binary, tape], stdin=PIPE, stdout=PIPE, text=True) as process:
        pair = Pair(process)
        try:
            record = exercise(pair, tape)
        finally:
            process.stdin.close()
            code = process.wait()
            (output/"access.json").write_text(json.dumps(pair.commands, indent=1)+"\n")
        require(code == 0, "Simulation failed")
    data = tape.read_bytes()
    require(len(data) == 9*pair.now, "Truncated recording")
    (output/"pins.gz").write_bytes(compress(data, compresslevel=6, mtime=0))
    record.update(binary=sha256(binary.read_bytes()).hexdigest(),
                  source=sha256(Path(__file__).with_name("package.cpp").read_bytes()).hexdigest(),
                  pins=sha256(data).hexdigest(), accesses=len(pair.commands))
    (output/"run.json").write_text(json.dumps(record, indent=2)+"\n")
    print(f"{record['accesses']} SPI commands, {record['clocks']} clocks", flush=True)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--report", type=bytes.fromhex)
    p.add_argument("--poll-gap", type=int, default=0)
    a = p.parse_args()
    require(0 <= a.poll_gap <= 48000, "Poll interval")
    run(a.binary.resolve(), a.out.resolve(), lambda pair, _: send_report(pair, a.report, a.poll_gap))
