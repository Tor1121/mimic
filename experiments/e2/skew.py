# SPDX-License-Identifier: Apache-2.0
"""Report every USB rate and phase, keeping rejected valid frames visible."""
from itertools import product
from pathlib import Path
import json
import re
import sys

from sweep import read

RATES = sorted({sign*r for sign in (1, -1) for r in (0, 100, 250, 500, 750, 1000, 1500, 2500)})
PHASES = tuple(range(1, 32, 2))


def verify(work, filename="skew"):
    _, result = read(work, filename, 480)
    source = (work / (filename+".log")).read_text()
    if not re.search(r"^480 passed in ", source, re.M):
        raise ValueError("No complete skew test")
    entries = [tuple(map(int, r)) for r in re.findall(
        r"^\.*SKEW (\d+) ([01]) (-?\d+) (-?\d+) (-?\d+)$", source, re.M)]
    if [r[:3] for r in entries] != list(product(PHASES, (0, 1), RATES)):
        raise ValueError("Missing, duplicate or reordered stimuli")
    raw = (work / (filename+".tsv")).read_text().splitlines()
    accepted = {rate: [] for rate in RATES}
    launches = set()
    for (phase, damage, rate, ack, sent), row in zip(entries, raw, strict=True):
        name = f"experiments/e2/check_skew.py::test_skew[{phase}-{bool(damage)}-{rate}]"
        prefix = f"{name}\t1\t{9380 + 2*(sent != -1)}\t"
        if not row.startswith(prefix):
            raise ValueError("Different RTL replay for " + name)
        if (ack, sent) == (-1, -1):
            if rate == 0 and not damage:
                raise ValueError("Lost nominal command")
            continue
        if damage or not 0 < ack < sent - 76 or sent != 2966:
            raise ValueError("False or mistimed release")
        launches.add(ack)
        accepted[rate].append(phase)
    return dict(**result, silent_clocks=8788, ack_cycles=sorted(launches), first_uart_cycle=2966,
                clean_released=sum(map(len, accepted.values())), damaged_released=0,
                phases_in_32nds=list(PHASES),
                accepted_phases_by_ppm={r: phases for r, phases in accepted.items()})


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
