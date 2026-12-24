# SPDX-License-Identifier: Apache-2.0
"""Check the relative IRQ release on a Pico or rehearse the same counter."""
import argparse
from pathlib import Path
import re

import on_pico_latency as T


def classify(rows):
    if len(rows) != 16 or any(row != rows[0] for row in rows):
        raise ValueError("missing rounds or unstable counts")
    empty, direct, longer, forced, forced_longer = rows[0]
    if empty or not 0 < direct < 64 or not 0 < forced < 64:
        raise ValueError("invalid idle or running counter")
    if longer != direct + 1 or forced_longer != forced + 1:
        raise ValueError("one extra NOP did not give one extra count")
    delta = direct - forced
    if delta not in (0, 1):
        raise ValueError(f"unexpected gap of {delta} counts")
    return delta


def check_log(data):
    lines = data.splitlines()
    if len(lines) != 18 or lines[0] != "D3T RP2040 1" or lines[-1] != "D3T END 16":
        raise ValueError("wrong board, version or length")
    rows = []
    for n, line in enumerate(lines[1:-1]):
        if not re.fullmatch(rf"D3T {n:02d}(?: [0-9]{{1,10}}){{5}}", line):
            raise ValueError(f"malformed round {n}")
        rows.append([int(x) for x in line.split()[2:]])
    return classify(rows)


def rehearse():
    from check_pico import Model

    b = Model()
    rows = []

    def issue(reg, value, extra):
        # Relative spacing only. No assumption about the number of APB
        # cycles a Cortex-M0+ takes for either store.
        b.sim.bus.write(b.addr[reg], value)
        b.sim.run(8 + extra)
        b.sim.bus.write(b.addr[T.CTRL], 0)

    T.measure(b, issue, lambda n, counts: rows.append(counts))
    return classify(rows), rows[0], b.sim.model.cycle


def test_relative_latency():
    gap, counts, _ = rehearse()
    assert gap == 1 and counts == [0, 8, 9, 7, 8]


def test_checker():
    import pytest

    def capture(counts):
        return "\n".join(["D3T RP2040 1", *(f"D3T {n:02d} {counts}" for n in range(16)), "D3T END 16"])

    good = capture("0 8 9 7 8")
    assert check_log(good) == 1
    assert check_log(capture("0 8 9 8 9")) == 0
    for bad in (good[:-1], good.replace("D3T 01", "D3T 02"),
                good.replace("0 8 9 7 8", "0 9 10 8 9", 1),
                capture("1 8 9 8 9"), capture("0 8 9 7 10"), capture("0 8 9 6 7")):
        with pytest.raises(ValueError):
            check_log(bad)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?")
    args = parser.parse_args()
    if args.capture:
        gap = check_log(args.capture.read_text())
        print("16 Pico rounds with stable one-count controls")
    else:
        gap, counts, clocks = rehearse()
        print(f"{clocks} model clocks, sample {counts}, no Pico")
    if gap:
        print("SM0_INSTR released the counter one clock later than IRQ_FORCE")
    else:
        print("SM0_INSTR and IRQ_FORCE released the counter at equal offsets")
