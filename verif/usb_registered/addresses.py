"""Extra nominal IN sweep. Print exceptions and keep a row for each address."""
import argparse
import csv
import ctypes
from pathlib import Path

from sweep import Bus, Host, exercise


def addresses(chip, output):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    rtl = ctypes.CDLL(str(chip.resolve()))

    def connect(cable):
        return Host(Bus(rtl, cable))

    with output.open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["speed", "case", "address", "mask_0", "mask_3", "mask_12"])
        for speed, case in (("low", "in"), ("full", "in"), ("full", "interrupt")):
            for addr in range(128):
                row = [speed, case, addr]
                for mask in (0, 3, 12):
                    try:
                        exercise(connect, case, speed == "full", mask, 0, True, in_addr=addr)
                        row.append("P")
                    except AssertionError as error:
                        if not str(error):
                            raise
                        row.append(str(error))
                        print(speed, case, addr, mask, error, flush=True)
                writer.writerow(row)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("chip", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    addresses(args.chip, args.output)
