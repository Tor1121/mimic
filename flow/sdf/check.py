"""Compare Icarus path readback with OpenSTA and summarize pin events."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import re
import sys
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[2]
period = json.loads((root / "src/config.json").read_text())["CLOCK_PERIOD"] * 1000
index = {"fast": 0, "slow": -1}[sys.argv[1]]


def ps(token):
    values = token.strip("()").split(":")
    return round(float(values[index] or 0) * 1000)


# Multiple conditional specify entries can represent the same pin pair.
# Check all copies, count the unconditional SDF entry only once.
actual = defaultdict(set)
for line in open("paths.txt"):
    inst, src, dst, rise, fall = line.split()
    actual[inst, src, dst].add((int(rise), int(fall)))

counts = defaultdict(Counter)
wires = {}
checks = 0
expected = set()
conditional = set()
for num, line in enumerate(open("trial.sdf"), 1):
    fields = line.split()
    if not fields:
        continue
    if fields[0] == "(CELLTYPE":
        cell = line.split('"')[1]
    elif fields[0] == "(INSTANCE":
        inst = fields[1].rstrip(")")
    elif fields[0] == "(TIMINGCHECK":
        checks += 1
    elif fields[0] == "(INTERCONNECT":
        wires[num] = tuple(map(ps, fields[3:]))
    elif fields[0] == "(IOPATH":
        key = inst, fields[1], fields[2]
        if line.startswith("     ("):
            counts[cell]["COND"] += 1
            conditional.add(key)
            continue
        assert key not in expected
        expected.add(key)
        pair = tuple(map(ps, fields[3:]))
        # Both PDK models use 10 ps precision. Exact half steps may
        # round either way after conversion through floating point.
        values = actual.get(key)
        if not values or any(abs(a - b) > 5 for v in values for a, b in zip(v, pair)):
            counts[cell]["mismatch"] += 1
            print("Mismatch", key, pair, values)
        else:
            counts[cell]["match"] += 1
            if values == {(0, 0)}:
                counts[cell]["zero"] += 1
assert conditional <= expected
total = sum(counts.values(), Counter())
for cell, stats in sorted(counts.items()):
    print(cell, dict(stats))
print("Total", dict(total), "Extra specify paths", actual.keys() - expected)

created = Counter()
written = defaultdict(list)
log = Path("run.log").read_text(errors="replace")
for number, message in re.findall(r"SDF INFO: trial.sdf:(\d+): (.*)", log):
    if message.startswith("Created a vpiInterModPath"):
        created[int(number)] += 1
    elif message.startswith("Putting delay:"):
        written[int(number)].append(round(float(message.split()[2]) * 1000))
print("Interconnect", len(wires), "created", sum(created.values()),
      "zero", sum(not any(pair) for pair in wires.values()))
print("Unsupported conditions", log.count("COND not supported."),
      "timing blocks", log.count("TIMINGCHECK not supported."))
assert "AUDIT_DONE" in log and "SDF ERROR" not in log and "Error:" not in log
assert not total["mismatch"] and total["match"]
assert log.count("COND not supported.") == total["COND"]
assert log.count("TIMINGCHECK not supported.") == checks
assert created == Counter(wires.keys())
assert all(tuple(written[n]) == pair for n, pair in wires.items())

# Python can flush the PASS banner in the middle of a buffered vvp
# line. Remove the banner, preserving both halves of the pin/clock log.
log = re.sub(r"[0-9.]+ns INFO +cocotb\.regression +test\.uart_transmit passed\n"
             r"[0-9.]+ns INFO +cocotb\.regression +\*+\n(?: +\*.*\n)+", "", log)
edges = [int(t) for t in re.findall(r"^rise (\d+)", log, re.M)]
assert len(edges) > 5 and all(b - a == period for a, b in zip(edges, edges[1:]))
drives = [int(t) for t in re.findall(r"^drive (\d+)", log, re.M) if int(t)]
print("Rises", len(edges), "drive times before rise (ps)",
      Counter((edges[0] - t) % period for t in drives))
assert drives and all((edges[0] - t) % period == 5000 for t in drives)

changes = defaultdict(list)
unknown = Counter()
previous = "x" * 24
for stamp, a, b, c in re.findall(r"^pins (\d+) (\w+) (\w+) (\w+)", log, re.M):
    now = int(stamp)
    current = a + b + c
    if now >= drives[0]:  # from reset release
        for i, (old, new) in enumerate(zip(previous, current)):
            pin = ("uo_out", "uio_out", "uio_oe")[i // 8] + f"[{7-i%8}]"
            if old != new:
                if old in "01" and new in "01":
                    changes[pin].append((now - edges[0]) % period)
                else:
                    unknown[pin] += 1
    previous = current
for pin, times in sorted(changes.items()):
    print(pin, len(times), "min/max ps", min(times), max(times), Counter(times).most_common(6))
print("Transitions involving X/Z", dict(unknown))
cases = ET.parse("results.xml").findall(".//testcase")
assert len(cases) == 1 and not len(cases[0])
case = cases[0].attrib
print(case)
assert Path(case["file"]).resolve() == root / "test/test.py"
assert case["name"] == "uart_transmit" and changes["uo_out[4]"]
