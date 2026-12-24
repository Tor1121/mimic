# SPDX-License-Identifier: Apache-2.0
"""Reconstruct the two measured recovery sweeps from accepted 16-byte bus records."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import Struct

RECORD = Struct("<HHBBIHB3x")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sections(folder, name, receipt):
    raw = (folder / (name + ".bus")).read_bytes()
    expected = receipt["tapes"][name]
    check(sha256(raw).hexdigest() == expected["sha256"], f"Different {name} tape")
    check(len(raw) == RECORD.size * expected["clocks"], "Tape length")
    check(all(not any(raw[i::RECORD.size]) for i in (13, 14, 15)), "Nonzero padding")
    trial = []
    for pads, mid, flag, address, value, levels, oe in RECORD.iter_unpack(raw):
        check(not (pads or mid or levels) and flag in (0, 2, 12), "Unexpected bus activity")
        if (flag, address, value) == (2, 0, 0x30):  # SM0 and SM1 restart
            yield trial
            trial = []
        trial.append((flag, address, value, oe))
    yield trial


def first(rows, sentinel):
    i = next(j for j, r in enumerate(rows) if r[3])
    marker = rows[i][3]
    check(marker in (1, 2) and rows[i][:3] == (12, 0x23, 2*marker - 1) and
          rows[i+1][:3] == (12, 0x23, 2*marker), "Wrong destination")
    launch = max(j for j, r in enumerate(rows) if r[:2] == (2, 0) and r[2] & 1)
    debug = [r[2] for r in rows[i+1:] if r[:2] == (12, 2)]
    check(debug == [(marker - 1) << 28], "Wrong timeout flag")
    if sentinel:
        start = next(j for j, r in enumerate(rows) if r[:3] == (2, 5, 64))
        flags = [r[2] for r in rows[start+1:] if r[:2] == (12, 4)]
        check(len(flags) >= 2 and all(v & 64 for v in flags), "IRQ6 lost")
    return marker, i - launch - 1


def pair(old, new):
    writes = [(r[1], r[2]) for r in new if r[0] == 2]
    check(writes == [(r[1], r[2]) for r in old if r[0] == 2], "Different writes")
    regs = dict(writes)
    ext = regs[0x28]
    program = [word for reg, word in writes if reg == 0x10]
    delay = (program[0] >> 8) & 31
    opcode = program[0] & 0xe0ff
    check(opcode in (0xc024, 0xa042) and program[1:5] == [0xe081, 2, 0xe082, 4],
          "Unexpected program")
    exact = bool(ext & (1 << 30))
    due = 1 + (regs[0x2e] if exact else 1 << ((ext >> 24) & 31))
    check(((5, 64) in writes) == (due == 9), "Wrong sentinel")
    irq = opcode == 0xc024
    if irq:
        # NOP at t0, IRQ CLEAR 4 after the delay. Visible one tick later.
        seen = None if len(program) == 5 else 2 + ((program[5] >> 8) & 31)
    else:
        # The first forced attempt follows the write to INSTR. An IRQ
        # raised by the host is visible on the following edge.
        start = next(i for i, r in enumerate(new) if r[:3] == (2, 0x24, 0x20c4))
        seen = next((i - start + 1 for i, r in enumerate(new) if r[:3] == (2, 5, 16)), None)
    enabled = bool(ext & (1 << 16))
    timeout = enabled and (seen is None or seen > due)
    mark, now = first(new, due == 9)
    prior, was = first(old, due == 9)
    check(mark == prior == 1 + int(timeout), "Wrong branch")
    if timeout:
        check(now == (due + 1 if irq else 0) and was == now + delay, "Wrong handler tick")
    else:
        check(was == now == (seen + 1 + delay if irq else delay), "Wrong normal tick")
    check(len(old) - len(new) == was - now, "Length change outside issue interval")
    check((old == new) == (was == now), "Unexpected change")
    return irq, delay, timeout, due == 9, enabled and seen == due, was - now


def reject(old, new, message):
    try:
        pair(old, new)
    except ValueError as exc:
        check(str(exc) == message, f"Wrong failure, {exc}")
        return
    raise ValueError(f"Accepted damage, expected {message}")


def controls(old, new):
    # Apply after archive validation to exercise semantic checks.
    bad = new.copy()
    bad[0] = (2, 0, 0x10, 0)
    reject(old, bad, "Different writes")
    i = next(j for j, r in enumerate(new) if r[3])
    bad = new.copy()
    bad[i] = (*bad[i][:3], 1)
    reject(old, bad, "Wrong destination")
    j = next(k for k, r in enumerate(old) if r[3])
    reject(old[:j-1] + old[j:], new, "Wrong handler tick")
    bad = new.copy()
    j = max(k for k, r in enumerate(new) if r[:2] == (12, 4))
    bad[j] = (12, 4, bad[j][2] & ~64, bad[j][3])
    reject(old, bad, "IRQ6 lost")


def review(folder):
    receipt = json.loads(Path(__file__).with_name("recovery.json").read_bytes())
    a, b = [sections(folder, name, receipt) for name in ("e1", "e2")]
    check(next(a) == next(b), "Different setup")
    stats, counts = Counter(), Counter()
    tested = False
    for old, new in zip(a, b, strict=True):
        irq, delay, timeout, sentinel, boundary, saving = pair(old, new)
        stats.update(launches=1, autonomous=int(irq), timeouts=int(timeout),
                     irq6_high=int(sentinel), boundary=int(boundary),
                     unchanged=int(old == new), shortened=int(saving > 0), clocks_saved=saving)
        if timeout:
            counts[delay] += 1
        if not tested and irq and sentinel and timeout and delay:
            controls(old, new)
            tested = True
    check(tested and stats["launches"] == 1408 and all(counts[d] == 20 for d in range(32)),
          "Missing coverage")
    return dict(stats, controls=4)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="directory written by recovery.py --save")
    print(json.dumps(review(parser.parse_args().folder), indent=2))
