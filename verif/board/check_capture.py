#!/usr/bin/env python3
"""Read a PulseView logic capture and compare sigrok's bytes with --expect."""
import argparse
import configparser
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import zlib
from decimal import Decimal


# Channel order, default bit or clock rate, minimum samples per bit/clock.
# Standard-speed 1-Wire needs the time resolution for short pulses instead.
PROTOCOLS = {
    "uart": (("rx",), 115200, 4),
    "i2c": (("scl", "sda"), 100000, 4),
    "spi": (("clk", "mosi", "cs"), 1000000, 4),
    "can": (("can_rx",), 1000000, 8),
    "onewire": (("owr",), None, None),
    "dmx512": (("dmx",), 250000, 4),
}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def metadata(archive):
    config = configparser.ConfigParser(interpolation=None)
    config.read_string(archive.read("metadata").decode("utf-8"))
    if [s for s in config if s.startswith("device ")] != ["device 1"]:
        raise ValueError("expected one device in the .sr metadata")
    device = config["device 1"]
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmg]?)(?:hz)?", device["samplerate"].lower())
    if not match:
        raise ValueError("invalid samplerate in .sr metadata")
    hz = Decimal(match[1]) * {"": 1, "k": 1000, "m": 1000000, "g": 1000000000}[match[2]]
    if not 0 < hz <= 2**64 - 1 or hz != int(hz):
        raise ValueError("expected a positive whole number of samples per second")
    count = int(device["total probes"])
    if not 1 <= count <= 8 or device.getint("unitsize", 1) != 1:
        raise ValueError("expected 1 to 8 logic probes packed in one byte per sample")
    names = {i: device[f"probe{i + 1}"] for i in range(count) if device.get(f"probe{i + 1}")}
    if not names:
        raise ValueError("no enabled probes in .sr metadata")
    return int(hz), names, device["capturefile"]


def samples(archive, base, dest):
    """Copy the packed bytes unchanged. Chunk 10 follows 9, even in a shuffled zip."""
    chunks = [name for name in archive.namelist() if name == base or name.startswith(base + "-")]
    ordered = [f"{base}-{i + 1}" for i in range(len(chunks))]
    if chunks == [base]:
        ordered = chunks  # older single-member recordings
    elif not chunks or set(ordered) != set(chunks):
        raise ValueError(f"missing or duplicate logic chunks for {base}")
    for name in ordered:
        with archive.open(name) as source:
            shutil.copyfileobj(source, dest)
    if not dest.tell():
        raise ValueError("empty logic capture")


def channels(protocol, args, names):
    roles = PROTOCOLS[protocol][0]
    pins = {}
    for i, item in enumerate(",".join(args).split(",")):
        if "=" in item:
            role, name = item.split("=", 1)
            role = role.lower()
        elif i < len(roles):
            role, name = roles[i], item
        else:
            raise ValueError("too many channels")
        if role in pins:
            raise ValueError(f"duplicate role {role}")
        matches = [k for k, v in names.items() if v == name]
        if not matches and name.isdecimal() and int(name) in names:
            matches = [int(name)]
        if len(matches) != 1 or matches[0] in pins.values():
            raise ValueError(f"unknown, ambiguous or reused channel {name!r}. Available probes {names}")
        pins[role] = matches[0]

    if protocol == "spi":
        if set(pins) - {"cs"} not in ({"clk", "mosi"}, {"clk", "miso"}):
            raise ValueError("SPI needs clk, one of mosi or miso, and optionally cs")
    elif set(pins) != set(roles):
        raise ValueError("expected channels " + ", ".join(roles))
    return pins


def check_rate(protocol, hz, rate):
    print("Digital levels only. Pulses between samples can be missed.")
    if hz < 40000000:
        print("Too few samples per bit to judge 10 Mbit/s Ethernet or 12 Mbit/s USB.")
    elif hz < 48000000:
        print("Too few samples per bit to judge 12 Mbit/s USB.")
    if protocol in ("ethernet", "10baset", "usb", "usbfs"):
        raise ValueError("refusing Ethernet and full-speed USB captures")
    if protocol not in PROTOCOLS:
        raise ValueError("unknown protocol. Choose " + ", ".join(PROTOCOLS))
    _, default, factor = PROTOCOLS[protocol]
    if rate is None:
        rate = default
    elif protocol in ("onewire", "dmx512"):
        raise ValueError(f"fixed speed for {protocol}")
    elif rate <= 0:
        raise ValueError("--rate must be positive")
    minimum = factor * rate if rate else 1000000
    if hz < minimum:
        raise ValueError(f"sample rate too low for {protocol}: need at least {minimum} Hz")
    return rate


def sigrok(raw, hz, decoder, annotations, *, numbers=False, offset=0):
    # Use bit positions, keeping arbitrary probe labels out of the decoder options.
    cmd = ["sigrok-cli", "-I", f"binary:numchannels=8:samplerate={hz}", "-i", "-",
           "-P", decoder, "-A", annotations]
    if numbers:
        cmd.append("--protocol-decoder-samplenum")
    raw.seek(offset)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    result = subprocess.run(cmd, stdin=raw, capture_output=True, text=True, env=env, timeout=300)
    if result.returncode or result.stderr.strip():
        raise ValueError("sigrok-cli failed: " + (result.stderr.strip() or str(result.returncode)))
    return [line.split(": ", 1) for line in result.stdout.splitlines()]


def dmx512(raw, hz, pin):
    """Like sw/tests/test_sigrok.py, use UART for back-to-back DMX slots."""
    rows = sigrok(raw, hz, f"uart:rx={pin}:baudrate=250000",
                  "uart=rx-data:rx-warnings:rx-break", numbers=True)
    # Only discard a framing error when sigrok confirms it was a break.
    frames = []
    values = [text for _, text in rows]
    i = 0
    while i < len(rows):
        if values[i:i + 3] == ["00", "Frame error", "Break condition"]:
            start, end = map(int, rows[i + 2][0].split()[0].split("-"))
            if (end - start) * 1000000 < 88 * hz:
                raise ValueError("short break for DMX512")
            if not frames:
                first_break = start
            frames.append(bytearray())
            i += 3
        elif frames and re.fullmatch("[0-9A-Fa-f]{2}", values[i]):
            frames[-1].append(int(values[i], 16))
            i += 1
        else:
            raise ValueError(f"expected a DMX512 break or slot, got {values[i]}")
    if not frames or not all(frames):
        raise ValueError("no DMX512 break and start code")
    # libsigrokdecode 0.5.3 can mistake a long idle high for a break.
    header = sigrok(raw, hz, f"dmx512:dmx={pin}", "dmx512=name:data",
                    offset=max(0, first_break - hz // 50000))
    fields = [value for _, value in header[:4]]
    if (len(fields) < 4 or fields[:3] != ["Break", "MAB", "Start code"]
            or int(fields[3].split()[0]) != frames[0][0]):
        raise ValueError(f"sigrok could not confirm the first DMX512 start code: {fields}")
    for frame in frames:
        print(f"Break, start code {frame[0]:02X}, {len(frame) - 1} slots")
    return b"".join(frames)


def decode(raw, hz, protocol, pins, rate):
    spec = ":".join(f"{role}={bit}" for role, bit in pins.items())
    if protocol == "dmx512":
        return dmx512(raw, hz, pins["dmx"])
    if protocol == "uart":
        decoder, annotations = f"uart:{spec}:baudrate={rate}", "uart=rx-data:rx-warnings:rx-break"
    elif protocol == "spi":
        line = "mosi" if "mosi" in pins else "miso"
        decoder, annotations = f"spi:{spec}", f"spi={line}-data:warnings"
    elif protocol == "i2c":
        decoder, annotations = f"i2c:{spec}", "i2c=addr-data:warnings"
    elif protocol == "can":
        decoder, annotations = f"can:{spec}:nominal_bitrate={rate}", "can=fields:warnings"
    else:
        decoder, annotations = f"onewire_link:{spec},onewire_network", "onewire_network=text"

    data = bytearray()
    rows = sigrok(raw, hz, decoder, annotations)
    for _, text in rows:
        if protocol in ("uart", "spi"):
            if not re.fullmatch("[0-9A-Fa-f]{2}", text):
                raise ValueError(f"{protocol} decoder warning: {text}")
            data.append(int(text, 16))
            continue
        print(text)
        if text.startswith(("Data write:", "Data read:", "Data byte ", "Data:", "ROM command:", "ROM error data:")):
            data.append(int(text.split(": ")[1].split()[0], 16))
        elif text.startswith("ROM:"):
            data.extend(int(text.split()[1], 16).to_bytes(8, "little"))
    if protocol == "can" and rows and rows[-1][1] != "End of frame":
        raise ValueError("incomplete CAN frame")
    return bytes(data)


def check(args):
    protocol = args.protocol.lower().replace("-", "")
    if protocol == "1wire":
        protocol = "onewire"
    expected = None
    if args.expect is not None:
        try:
            expected = bytes.fromhex(args.expect)
        except ValueError:
            raise ValueError("--expect needs hex byte pairs, e.g. '00 FF 55'") from None
        if not expected:
            raise ValueError("--expect needs at least one byte")
    with zipfile.ZipFile(args.file) as archive, tempfile.TemporaryFile() as raw:
        hz, names, base = metadata(archive)
        print(f"{args.file}  {hz} Hz  ({1e9/hz:.2f} ns/sample)")
        print("SHA-256", sha256(args.file))
        rate = check_rate(protocol, hz, args.rate)
        pins = channels(protocol, args.channels, names)
        unit = {"uart": "baud", "can": "bit/s", "dmx512": "bit/s"}.get(protocol, "Hz")
        speed = f"{rate} {unit}" if rate else "standard speed"
        print(protocol, speed, " ".join(f"{k}={names[v]} (bit {v})" for k, v in pins.items()))
        samples(archive, base, raw)
        got = decode(raw, hz, protocol, pins, rate)
    print("Decoded:", got.hex(" ").upper() or "(no bytes)")
    if expected is None:
        print("No --expect given. No match checked.")
        return 1
    print("Expected:", expected.hex(" ").upper())
    print("MATCH" if got == expected else "MISMATCH")
    return 0 if got == expected else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", metavar="FILE")
    parser.add_argument("--protocol", required=True, help="UART, I2C, SPI, CAN, 1-Wire or DMX512")
    parser.add_argument("--channels", required=True, nargs="+", help="probe names or indices, e.g. scl=D1,sda=D0")
    parser.add_argument("--rate", type=int, help="UART baud, CAN bit/s or I2C/SPI clock Hz")
    parser.add_argument("--expect", metavar="HEX", help="all data bytes in time order, e.g. '00 FF 55'")
    args = parser.parse_args()
    try:
        return check(args)
    except KeyError as exc:
        print(f"Missing .sr metadata or field: {exc}", file=sys.stderr)
        return 2
    except (OSError, EOFError, ValueError, RuntimeError, configparser.Error, zipfile.BadZipFile, zlib.error,
            subprocess.TimeoutExpired) as exc:
        print(f"Cannot check capture: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
