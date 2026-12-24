#!/usr/bin/env python3
"""The laptop's side of the Modbus test (docs/parts-tests.md): a master made
with the library MinimalModbus, which other people wrote.

    pip install minimalmodbus
    python3 sw/pc/parts_modbus.py COM8               (Linux: /dev/ttyUSB0)

Start the test on the Pico first. At the end this program writes its verdict
into Mimic's register 15, so that the Pico prints PASS or FAIL.
"""
import argparse
import random
import sys
import time

FIXED = [0x1234, 0xABCD, 0x0000, 0xFFFF]            # what Mimic holds in registers 0 to 3
GOOD, BAD = 0x600D, 0x0BAD


def check(device, rounds=30, log=print, rng=random):
    """device: a minimalmodbus.Instrument, or anything with its two methods."""
    wrong = 0
    for k in range(rounds):
        value = rng.randrange(0x10000)
        try:
            fixed = device.read_registers(0, 4)
            device.write_register(4 + k % 8, value, functioncode=6)
            back = device.read_registers(4 + k % 8, 1)[0]
        except (OSError, ValueError) as error:      # (MinimalModbus: no answer, wrong CRC, wrong address)
            log("round %d: %s" % (k, error))
            wrong += 1
            continue
        if fixed != FIXED or back != value:
            log("round %d: registers 0 to 3 are %s, wrote %04x and read %04x" % (k, fixed, value, back))
            wrong += 1
    log("%d rounds, %d wrong" % (rounds, wrong))
    device.write_register(15, BAD if wrong else GOOD, functioncode=6)
    return not wrong


def main():
    p = argparse.ArgumentParser(description="Read and write Mimic's Modbus registers.")
    p.add_argument("port", help="COM8, /dev/ttyUSB0 ...")
    p.add_argument("--address", type=int, default=0x11)
    p.add_argument("--baud", type=int, default=9600)
    a = p.parse_args()
    import minimalmodbus
    device = minimalmodbus.Instrument(a.port, a.address)
    device.serial.baudrate = a.baud
    device.serial.timeout = 0.3
    device.clear_buffers_before_each_transaction = True
    time.sleep(0.1)
    ok = check(device)
    print("laptop: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
