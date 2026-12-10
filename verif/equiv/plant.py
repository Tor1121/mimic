#!/usr/bin/env python3
"""One wrong gate in a netlist, to see the comparison fail.

    plant.py IN.nl.v OUT.nl.v

The NAND nearest the middle of the file becomes a NOR (or, if the netlist
has no two-input NAND, a NOR becomes a NAND). Both cells have the same
pins, so the netlist still reads; it is no longer the same circuit.
"""
import sys

PAIRS = (("sg13cmos5l_nand2_1 ", "sg13cmos5l_nor2_1 "), ("sg13cmos5l_nor2_1 ", "sg13cmos5l_nand2_1 "))


def plant(text):
    for old, new in PAIRS:
        i = text.find(old, len(text) // 2)
        if i < 0:
            i = text.find(old)
        if i >= 0:
            return text[:i] + new + text[i + len(old):]
    raise SystemExit("plant.py: no cell to change")


if __name__ == "__main__":
    open(sys.argv[2], "w").write(plant(open(sys.argv[1]).read()))
