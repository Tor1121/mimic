# SPDX-License-Identifier: Apache-2.0
"""One cold start and a continuous recording. Only SPI can touch the chip."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from subprocess import PIPE, Popen

from clear import clear_at_power_on
from mimic import regs as R
from mimic.spi import SpiBus
from mimic.store import StoreHost

from pulse_rx import arm, read, rearm


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


class Pins:
    def __init__(self, process):
        self.process = process
        self.origin = None
        self.commands = []
        self.now = 0
        require(self.answer(12) == "ready", "Reset")

    def answer(self, clocks):
        fields = self.process.stdout.readline().split()
        require(len(fields) == 3, "Missing simulation output")
        self.now += clocks
        played = 0 if self.origin is None else self.now - self.origin
        require([self.now, played] == list(map(int, fields[1:])), "Clock count")
        return fields[0]

    def ask(self, request, ticks):
        self.process.stdin.write(request + "\n")
        self.process.stdin.flush()
        return self.answer(ticks)

    def play(self):
        self.origin = self.now
        require(self.ask("play", 0) == "ok", "Start of recorded input")

    def idle(self, count):
        require(count >= 0 and self.ask(f"idle {count}", count) == "ok", "Idle time")

    def exchange(self, data):
        start = self.now
        ticks = 6 if data[0] & 128 else 8
        rx = self.ask("spi " + data.hex(), (8*len(data) + 2)*ticks)
        require(len(rx) == 2*len(data), "Bad MISO length")
        self.commands.append([start, ticks, data.hex(), rx])
        return bytes.fromhex(rx)


def capture(executable, paths, intervals):
    results = []
    with Popen([executable, *paths], stdin=PIPE, stdout=PIPE, text=True) as process:
        pins = Pins(process)
        bus = SpiBus(pins.exchange, pins.idle, xfer_write=pins.exchange)
        host = StoreHost(bus)
        require(bus.read(R.SYSCFG) == 0, "Cold reset state")
        clear_at_power_on(host)
        arm(host)
        pins.play()
        print("Receiver active at", pins.origin, flush=True)
        for slot, (length, quiet) in enumerate(intervals):
            start = pins.now
            pins.idle(quiet)
            receipt = read(host)
            print("Slot", slot + 1, "at", pins.now, json.dumps(receipt), flush=True)
            require(receipt["complete"], "Frame did not complete")
            rearm(host)
            require(pins.now == start + quiet + 5796, "Unexpected service time")
            results.append(dict(start=start, length=length, quiet=quiet,
                                service=pins.now-start-quiet, receipt=receipt))
            pins.idle(length + start - pins.now)
        process.stdin.close()
        require(process.wait() == 0, "Package driver failed")
    return dict(origin=pins.origin, clocks=pins.now, results=results, spi=pins.commands)


def layout(name, recordings):
    if name == "pilot":
        files = [recordings / "55.bin", recordings / "55-bad.bin"]
        return files, [(224048, 192000)] * 2
    files = [recordings / (name + ".bin")]
    return files, [(432000, 240000)] * (63 if name == "series" else 3)


def run(executable, recordings, name, output):
    paths, intervals = layout(name, recordings)
    inputs = {path.name: sha256(path.read_bytes()).hexdigest() for path in paths}
    require(sum(p.stat().st_size for p in paths) == sum(t[0] for t in intervals),
            "Unexpected recording length")
    trace = capture(executable, paths, intervals)
    trace.update(name=name, inputs=inputs,
                 executable=sha256(executable.read_bytes()).hexdigest())
    require(inputs == {p.name: sha256(p.read_bytes()).hexdigest() for p in paths},
            "Input changed during capture")
    with output.open("x") as f:
        json.dump(trace, f, separators=(",", ":"))
        f.write("\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("recordings", type=Path)
    parser.add_argument("name", choices=["pilot", "clean", "changed", "series"])
    parser.add_argument("output", type=Path)
    run(**vars(parser.parse_args()))
