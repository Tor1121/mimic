"""Identify the one additional path in the simulator and check all SRAM data bits."""
from pathlib import Path
import json
import re
import sys


def inspect(folder, netlist):
    source = netlist.read_text()
    low = set(re.findall(r"^\s*sg13cmos5l_tielo\s+\S+\s+\(\.L_LO\((\w+)\)\);", source, re.M))
    for pin in ("A_BIST_CLK", "A_BIST_EN"):
        wire, = re.findall(r"\." + pin + r"\((\w+)\)", source)
        if wire not in low:
            raise ValueError("Memory test input is not tied low")
    pins = {}
    for line in (folder / "paths.txt").read_text().splitlines():
        cell, start, end, up, down = line.split()
        if end == "A_DOUT":
            if start in pins:
                raise ValueError("Unexpected duplicate SRAM path")
            pins[start] = (cell, int(up), int(down))
    cell, up, down = pins["A_CLK"]
    if pins != {"A_CLK": (cell, up, down), "A_BIST_CLK": (cell, 1000, 1000)}:
        raise ValueError("Unexpected SRAM path")
    bits = set()
    warnings = 0
    pattern = re.compile(r"INTERCONNECT with port1 = (\w+)\.A_DOUT index = (\d+),")
    with (folder / "run.log").open(errors="replace") as log:
        for line in log:
            if "SDF WARNING:" in line:
                if "COND not supported." not in line and "TIMINGCHECK not supported." not in line:
                    raise ValueError("Unhandled SDF warning")
                warnings += 1
            match = pattern.search(line)
            if match:
                if match[1] != cell:
                    raise ValueError("Wrong SRAM instance")
                bits.add(int(match[2]))
    if bits != set(range(16)):
        raise ValueError("Missing memory output delay")
    return dict(memory_output_bits=len(bits), test_clock_tied_low=True, test_enable_tied_low=True,
                clock_to_output_ps=[up, down], warnings=warnings)


if __name__ == "__main__":
    print(json.dumps(inspect(*map(Path, sys.argv[1:])), indent=2))
