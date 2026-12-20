"""Check each port transition between samples, allowing the bits to arrive in any order."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

HALF = 10417
PERIOD = HALF * 2


def changes(folder):
    """Use the monitor's picosecond time stamps. Keep successive changes to the same bit."""
    last = "x" * 24
    active = False
    records = defaultdict(list)
    with (folder / "ports.log").open() as log:
        for line in log:
            if line.startswith("h "):
                active = line.split()[2][0] == "1"
            elif line.startswith("o "):
                kind, stamp, value = line.split()
                assert len(value) == 24
                if active:
                    cycle, offset = divmod(int(stamp) - HALF, PERIOD)
                    for bit, (old, new) in enumerate(zip(last, value)):
                        if old != new:
                            records[cycle, bit].append((new, offset))
                last = value
    return records


def inspect(rtl, gates):
    wanted = changes(rtl)
    got = changes(gates)
    digest = hashlib.sha256()
    offsets = defaultdict(list)
    enable_lead = []
    for cycle, bit in sorted(wanted.keys() | got.keys()):
        before = wanted[cycle, bit]
        after = got[cycle, bit]
        if [state for state, _ in before] != [state for state, _ in after]:
            raise ValueError(f"Output change at cycle {cycle}, column {bit} differs: {before} vs {after}")
        assert all(delay == 0 for _, delay in before)
        for value, delay in after:
            digest.update(f"{cycle} {bit} {value}\n".encode())
            offsets[cycle].append(delay)
            # Monitor columns are dedicated outputs, shared outputs, enables.
            if bit >= 16 and value == "1":
                data = got.get((cycle, bit - 8))
                if data:
                    enable_lead.append(data[-1][1] - delay)
    assert offsets
    return dict(changes=sum(map(len, offsets.values())), cycles=len(offsets),
                transitions_sha256=digest.hexdigest(),
                same_bit_changed_twice=sum(len(a) > 1 for a in got.values()),
                latest_ps=max(max(v) for v in offsets.values()),
                max_skew_ps=max(max(v) - min(v) for v in offsets.values()),
                enables_with_data=len(enable_lead),
                enables_before_data=sum(x > 0 for x in enable_lead),
                largest_enable_lead_ps=max([0] + enable_lead))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    print(json.dumps(inspect(*map(Path, sys.argv[1:])), indent=2))
