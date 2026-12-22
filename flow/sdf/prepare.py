"""Adapt LibreLane's flat OpenSTA output in an empty simulation directory."""
import re
import sys
from pathlib import Path

netlist, delays, corner = sys.argv[1:]
net = Path(netlist).read_text()
sdf = Path(delays).read_text()
assert '(TIMESCALE 1ns)' in sdf and '(DIVIDER .)' in sdf

# OpenSTA omits the middle of equal voltage and temperature bounds.
# With -Ttyp the simulator requires that metadata as well as the delays.
if corner == "typ":
    sdf, count = re.subn(r"\((VOLTAGE|TEMPERATURE) (-?[0-9.]+)::\2\)",
                         r"(\1 \2:\2:\2)", sdf)
    assert count == 2

# Escape conventions differ. Only change instance identifiers, never nets.
instance = re.compile(r'^( \w+ )\\(\S+)(?= +\()', re.M)
names = {name: f"sdfinst{i}" for i, (_, name) in enumerate(instance.findall(net))}
assert "sdfinst" not in net and names
net = instance.sub(lambda m: m[1] + names[m[2]], net)
sdf = re.sub(r'\w+(?:\\[.\[\]]\w*)+', lambda m: names[m[0].replace(chr(92), "")], sdf)
assert "\\" not in sdf
print("Renamed instances", len(names))
Path("dut.v").write_text(net)

# The SRAM specify block has one vector path. Take the outer bound
# separately for rise and fall, keeping OpenSTA's triplet format.
memory = re.compile(r'^    \(IOPATH A_CLK A_DOUT\[(\d+)\] \(([\d.:]+)\) \(([\d.:]+)\)\)$', re.M)
bits = memory.findall(sdf)
assert sorted(int(b) for b, _, _ in bits) == list(range(16))
bound = {"slow": max, "typ": max, "fast": min}[corner]


def envelope(values):
    return ":".join(bound(column, key=float) for column in zip(*(v.split(":") for v in values)))


_, rise, fall = zip(*bits)
arc = f"    (IOPATH A_CLK A_DOUT ({envelope(rise)}) ({envelope(fall)}))"
print(arc)
sdf = memory.sub(lambda m: arc if m[1] == "0" else "", sdf)
# Icarus also rejects bit selections in SRAM checks.
start = sdf.index('  (CELLTYPE "RM_IHPSG13_1P_1024x16_c2_bm_bist")')
end = sdf.index('\n )', start)
ram = sdf[start:end]
assert ram.count("(TIMINGCHECK") == 1
sdf = sdf[:start] + ram[:ram.index("  (TIMINGCHECK")] + sdf[end:]
Path("trial.sdf").write_text(sdf)
