"""Run identical host transactions on a compiled core without wire delays."""
import argparse
from collections import Counter
import csv
import ctypes
from pathlib import Path

from mimic import regs
from mimic.host import Host
from usb_split import CASES, descriptor_probe, exercise

ALL = (*CASES, "descriptor")


class Bus:
    def __init__(self, rtl, cable):
        self.rtl, self.cable = rtl, cable
        rtl.start_chip()
        rtl.cycle.restype = ctypes.c_uint32
        assert self.read(regs.ID) == 0x4d494d43

    def tick(self, addr=-1, write=False, data=0):
        value = self.rtl.drives()
        pins = self.cable.sample(value >> 8, value & 255)
        return self.rtl.cycle(pins, pins, addr, write, data)

    def write(self, addr, data):
        self.tick(addr, True, data)
        if regs.is_sequenced(addr):
            self.idle(2)
        elif addr in (regs.STORE_PTR, regs.STORE_DATA):
            self.idle(1)

    def read(self, addr):
        value = self.tick(addr)
        if addr == regs.STORE_DATA:
            self.idle(1)
        return value

    def idle(self, count=1):
        for _ in range(count):
            self.tick()


def sweep(chip, output, modes, cases):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    rtl = ctypes.CDLL(str(chip.resolve()))

    def connect(cable):
        return Host(Bus(rtl, cable))

    counts = Counter()
    with output.open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow("mode speed case bit_time_ppm delay_mask result".split())
        for mode in modes:
            for speed, delta in (("low", 2500), ("full", 500)):
                for case in cases:
                    if speed == "low" and case not in ("enumerate", "in", "out", "descriptor"):
                        continue
                    subtotal = Counter()
                    for ppm in (0, -delta, delta):
                        for mask in range(16):
                            try:
                                if case == "descriptor":
                                    result = descriptor_probe(connect, speed == "full", mask, ppm, mode == "registered")
                                else:
                                    exercise(connect, case, speed == "full", mask, ppm, mode == "registered")
                                    result = "P"
                            except AssertionError as error:
                                if not str(error):
                                    raise
                                result = str(error)
                            writer.writerow((mode, speed, case, ppm, mask, result))
                            stream.flush()
                            counts[mode, result == "P"] += 1
                            subtotal[result] += 1
                    print(mode, speed, case, dict(subtotal), flush=True)
    print(counts)
    if counts["registered", False]:
        raise SystemExit("registered failures")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("chip", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--modes", nargs="+", default=["stock", "registered"], choices=("stock", "registered"))
    cli.add_argument("--cases", nargs="+", default=ALL, choices=ALL)
    args = cli.parse_args()
    sweep(args.chip, args.output, args.modes, args.cases)
