# SPDX-License-Identifier: Apache-2.0
"""Exact sample sensitivity for one recorded wire, using integer transition times."""
from argparse import ArgumentParser
from gzip import decompress
import json
from pathlib import Path
import re

from timing import Side, U, require, wire


def spans(groups, target, omit, flight=0):
    previous = -1
    for on, off, a, b, who in groups:
        require(on>=previous and off>on, "Overlapping senders")
        previous = off
        if who is target or (on, off)==omit:
            continue
        data = who.line[a:b]
        require(data[0]==data[-1]==2, "Missing idle guard")
        for change in re.finditer(b"\x00+|\x01+|\x02+", data):
            if change.start():
                t = who.drive(a+change.start()) + flight
                yield t, data[change.start()-1] << 2, data[change.start()] << 2


def evaluate(changes, target, rising_only):
    # A sample tied with a transition sees the old level. For a later
    # transition to affect a sample, it must reach the following edge.
    step = target.half*(2 if rising_only else 1)
    origin = target.phase + (target.half if rising_only else 0)
    raw = target.rd if rising_only else None
    limiting = None
    total = 0
    for time, before, after in changes:
        k = (time-origin)//step + 1
        delay = origin + k*step-time
        require(0 < delay <= step and before!=after, "Bad edge arithmetic")
        if rising_only:
            first, second = raw[k-1], raw[k]
        else:
            first = target.mid[k//2] if k%2 else target.rd[k//2-1]
            second = target.rd[k//2] if k%2 else target.mid[k//2]
        require(first & 12 == before and second & 12 == after, "Transition not bracketed")
        if limiting is None or limiting["delay_ticks"]>delay:
            limiting = dict(delay_ticks=delay, sample=k, time=time, phase=origin,
                            step=step, old=before, new=after)
        total += 1
    require(total and limiting and all(b[0]-a[0]>step for a,b in zip(changes,changes[1:])),
            "An interval could contain two transitions")
    # Recompute the two cases from the exact sample time on either side
    # of the minimum. Check *all* transitions, including simultaneous ties.
    for delta in (limiting["delay_ticks"]-1, limiting["delay_ticks"]):
        moved = sum((t+delta-origin)//step != (t-origin)//step for t, _, _ in changes)
        if delta < limiting["delay_ticks"]:
            require(moved==0, "Delay below the minimum changed a sample")
        else:
            require(moved>0, "No change at boundary")
    return dict(limiting, sample_count=total, tied_minima=moved)


def margins(folder, result):
    run = json.loads((folder/"run.json").read_bytes())
    host = Side("host", U, 0, decompress((folder/"host.gz").read_bytes()))
    device = Side("device", U+run["offset"], run["phase"], decompress((folder/"device.gz").read_bytes()))
    groups = sorted(host.groups()+device.groups(), key=lambda r:r[0])
    rows = {}
    flight = run.get("delay_ps", 0)*96
    require(flight == result.get("flight_ticks", 0), "Different line delay")
    for target in (host, device):
        omit = tuple(result["missing"]) if target is device and result["missing"] else None
        peer = wire(groups, target, omit, flight)
        require(peer==result["peer"][target.name], "Unrelated observation")
        changes = list(spans(groups, target, omit, flight))
        require(len(changes)==peer["transitions"], "Different transition count")
        rows[target.name] = dict(rising=evaluate(changes, target, True),
                                 both=evaluate(changes, target, False))
    return rows


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("timing", type=Path)
    a = p.parse_args()
    require(__debug__, "Assertions required")
    print(json.dumps(margins(a.folder, json.loads(a.timing.read_bytes())), indent=2))
