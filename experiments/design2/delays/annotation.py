"""Check the simulator's path readback and every routed wire delay."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys


def inspect(folder, corner):
    side = {"fast": 0, "slow": -1}[corner]

    def ps(text):
        return round(float(text.strip("()").split(":")[side] or "0") * 1000)

    cells = defaultdict(set)
    with (folder / "paths.txt").open() as paths:
        for line in paths:
            inst, src, dst, up, down = line.split()
            cells[inst, src, dst].add((int(up), int(down)))
    wires, seen, conditional = {}, set(), set()
    blocks = conditions = 0
    with (folder / "trial.sdf").open() as stream:
        for number, line in enumerate(stream, 1):
            fields = line.split()
            if not fields:
                continue
            if fields[0] == "(INSTANCE":
                cell = fields[1].rstrip(")")
            elif fields[0] == "(TIMINGCHECK":
                blocks += 1
            elif fields[0] == "(INTERCONNECT":
                wires[number] = tuple(map(ps, fields[3:]))
            elif fields[0] == "(IOPATH":
                key = cell, fields[1], fields[2]
                if line.startswith("     ("):
                    conditions += 1
                    conditional.add(key)
                    continue
                assert key not in seen and cells[key], key
                seen.add(key)
                up, down = map(ps, fields[3:])
                # The cell models round each value to the nearest 10 ps.
                for measured in cells[key]:
                    assert abs(up - measured[0]) <= 5 and abs(down - measured[1]) <= 5, key
    assert seen and conditional <= seen and wires
    extras = set(cells) - seen
    if extras:
        # The SRAM model includes a clock for its built-in test. The
        # separate memory check verifies that this input is tied low.
        assert len(extras) == 1
        instance, start, end = next(iter(extras))
        assert (start, end) == ("A_BIST_CLK", "A_DOUT")
        assert (instance, "A_CLK", end) in seen
    created = Counter()
    assigned = defaultdict(list)
    counts = Counter()
    pattern = re.compile(r"SDF INFO: trial.sdf:(\d+): (.*)")
    with (folder / "run.log").open(errors="replace") as stream:
        for line in stream:
            assert "SDF ERROR" not in line and "Error:" not in line, line
            for token in ("AUDIT_DONE", "COND not supported.", "TIMINGCHECK not supported."):
                counts[token] += line.count(token)
            message = pattern.search(line)
            if message:
                number, action = int(message[1]), message[2]
                if action.startswith("Created a vpiInterModPath"):
                    created[number] += 1
                elif action.startswith("Putting delay:") and number in wires:
                    assigned[number].append(round(float(action.split()[2]) * 1000))
    assert counts["AUDIT_DONE"] == 1
    assert counts["COND not supported."] == conditions
    assert counts["TIMINGCHECK not supported."] == blocks
    assert created == Counter(wires.keys())
    assert {n: tuple(values) for n, values in assigned.items()} == wires
    return dict(corner=corner, paths_checked=len(seen), extra_paths=len(set(cells) - seen),
                wire_delays=len(wires), zero_wire_delays=sum(not any(v) for v in wires.values()),
                ignored_conditions=conditions, ignored_check_blocks=blocks)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    print(json.dumps(inspect(Path(sys.argv[1]), sys.argv[2]), indent=2))
