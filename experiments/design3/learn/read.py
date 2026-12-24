# SPDX-License-Identifier: Apache-2.0
"""Decode the two teaching sessions and their replies without a chip model or assembler."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack
from zlib import decompressobj

HERE = Path(__file__).resolve().parent
LAYERS = {"fair": (True, True), "priority": (False, True), "alone": (False, False)}
BLANK = [0xa00b, 0xb803] + [0xe000, 0xa0a0] * 15
# The same 483 clocks between the optional arbiter write and the enable
# command. Any lesson, even a different table, must use this exact boot.
UPLOAD = "d0f0f51ede8478b8b9265455d90bdd4b7e085da77b16b0e679897d42043db9f5"


def check(ok, error):
    if not ok:
        raise ValueError(error)


def stations(levels, signals, fair, workers, exhaustive=True):
    """Input levels and dedicated outputs only. Each element spans one clock."""
    n = len(levels)
    check(n and all(not (x & ~0xc0ff) for x in levels), "unexpected input")
    check(len(signals) == n and all(not (value & ~0xf7) for value in signals), "spare output")
    beats = [i for i, v in enumerate(signals) if v & 4]
    clock_grid = [0, *range(102, n, 99)]
    if workers:
        check(set(beats) <= set(clock_grid) and beats[:2] == [0, 102], "background beat")
    else:
        check(not beats, "workers running")
    ready = [v & 3 for v in signals]
    check(not ready[0], "did not start low")
    changes = [(i, r) for i, r in enumerate(ready) if i and r != ready[i-1]]
    out = [v >> 4 for v in signals]
    start = next((i for i, v in enumerate(levels) if v), n)
    check(start < n, "missing lesson")
    table = [0] * 16
    summaries = []
    previous, held = 0, 0
    skipped = set()
    # SM1 owns the release at 200 and every 198 clocks thereafter.
    # Two inserted loads preserve this phase.
    def handoff(ask):
        return 200 + 198*((ask-200+197)//198)

    answered = fair or not workers
    while True:
        teach = []
        while start < n and levels[start] & 0xc000 == 0x8000:
            word = levels[start] & 0xff
            check(levels[start:start+24] == [0x8000 | word]*16 + [word]*8, "lesson timing")
            check(not any(ready[start:start+24]), "ready during lesson")
            key, new = word & 15, word >> 4
            teach.append((key, new))
            if key:
                table[key] = new
            start += 24
        check(teach and levels[start:start+410] == [0xc002]*10+[2]*400, "commit")
        summary = dict(examples=len(teach), table="".join(f"{b:x}" for b in table[1:]), commit=start)
        first = start+410
        release = next((j for j in range(first, n) if levels[j] == 1), n)
        stop = release - 6
        check(first < stop and levels[stop:release] == [2]*6, "missing query or flush")
        qu = levels[first:stop]
        check(all(k and k & ~30 == 0 for k in qu), "illegal query")
        keys = [k//2 for k in qu]
        expect = {(i, j) for i in range(1, 16) for j in range(1, 16)}
        if exhaustive:
            for parity in [0, 1]:
                rows = set(zip(keys[parity::2], keys[parity+1::2]))
                check(rows == expect, f"not every adjacent pair at parity {parity}")
        summary["queries"] = len(keys)
        if answered:
            check(len(changes) >= 2, "missing ready")
            (left, a), (right, b) = changes[:2]
            del changes[:2]
            check((a, b) == (1, 3) and start < left < right < first and right-left == 99,
                  "wrong ready order or spacing")
            grant = handoff(start+5) if workers else start+5
            check(left == grant + 100 and right-(start+5) <= 398, "wrong start")
            skipped.update([left, right])
            check(all(r == 3 for r in ready[first:release]), "lost enable")
            check(out[previous:left+2] == [held]*(left+2-previous), "data while reloading")
            # Include the warm-up, drain, and final two replies in flight
            # when the teaching command arrives.
            previous = min(n, release+3)
            for i in range(left+2, previous):
                key = levels[i-3] >> 1
                check(out[i] == table[key], f"reply at {i} for key {key}")
            held = table[1]
            summary.update(ready=[left, right], both_after=right-start, latency=3, answers=len(keys))
        else:
            check(not changes and all(s == 0 for s in out), "unexpected response")
            summary.update(ready=[], answers=0)
        summaries.append(summary)
        if release == n:
            break
        check(levels[release:release+414] == [1]*4+[0]*410, "return command")
        check(answered and changes[:2] == [(release+3, 2 if (release+3-left)%2 == 0 else 1),
                                           (release+4, 0)], "return handshake")
        resume = handoff(release+3)
        skipped.update([resume+100, resume+199])
        del changes[:2]
        start = release + 414
        check(start < n, "missing second lesson")
    check(not changes, "extra ready transition")
    if workers:
        missing = set(clock_grid)-set(beats)
        check(missing == skipped, "wrong background slot")
    return summaries


def raw_tape(record):
    payload = decompressobj()
    raw = payload.decompress(b64decode(record["tape"], validate=True))
    check(payload.eof and not payload.unused_data, "trace framing")
    check(len(raw) == 16*record["clocks"] and sha256(raw).hexdigest() == record["sha256"], "trace hash")
    return raw


def unpack(record):
    layout = list(iter_unpack("<HHBBIHB3s", raw_tape(record)))
    for pads, mid, flags, addr, value, out, oe, pad in layout:
        check(not (mid or oe or out & 255 or pad != bytes(3)) and pads & 0x3f00 == 0x0100, "wiring")
        check(flags in (0, 2, 12) and (flags or not (addr or value)), "unchecked access")
    return layout


def inspect(record, mode, exhaustive=True):
    fair, workers = LAYERS[mode]
    rows = unpack(record)
    u, end = record["setup"], record["stop"]
    before, work, after = rows[:u], rows[u:end], rows[end:]
    check(u == 484+fair and u < end <= len(rows) and
          all(r[0] == 256 and not r[5] for r in before), "setup pins")
    writes = [r[2:5] for r in before if r[2]]
    check(all(f == 2 for f,_,_ in writes), "unexpected setup read")
    check([b for b in writes if b[1] == 107] == [(2,107,1)]*fair, "arbiter")
    check(writes[fair:fair+33] == [(2,27,0)] + [(2,28,w) for w in BLANK], "prefilled code")
    check(writes[-2:] == [(2,31,0xe4000000), (2,0,0xf0f if workers else 0xc0c)], "start")
    check(sha256(raw_tape(record)[16*fair:16*(u-1)]).hexdigest() == UPLOAD, "different upload")
    check(all(not r[2] for r in work), "host active during service")
    receipt = stations([r[0] ^ 256 for r in work], [r[5] >> 8 for r in work], fair, workers, exhaustive)
    code = BLANK.copy()
    for i, value in enumerate(receipt[-1]["table"], 1):
        code[i*2] |= int(value, 16)
    check(record["memory"] == code, "wrong generated instructions")
    events = [r[2:5] for r in after if r[2]]
    check(events[:34] == [(2,0,0),(2,27,0)] + [(12,28,w) for w in code], "SRAM readback")
    reads = events[34:]
    count = 2 if fair or not workers else 0
    check(len(reads) == count*96 and record["fetched"] == [code]*count, "readback length")
    check(len(after) == 477 + count*96 and all(row[0] == 258 for row in after), "readback clocks")
    final = ((code[2] & 15) << 4) + 3 if count else 0
    if workers and len(work) >= 102 and (len(work)-102)%99 == 0:
        final |= 4
    check(all(r[5] == final << 8 for r in after), "readback pins")
    check([i for i, r in enumerate(after) if r[2]] ==
          [0] + list(range(411, 477, 2)) + list(range(477, len(after))), "readback schedule")
    for j in range(count):
        reg = 0x44 + 16*j
        # A read sees the PC from before the preceding forced jump.
        initial = 3 - (len(work) - receipt[-1]["ready"][j]) % 2
        for i, word in enumerate(code):
            base = 96*j + 3*i
            branch, pc, instruction = reads[base:base+3]
            check(branch == (2,reg,i) and pc == (12,reg-1,i-1 if i else initial) and
                  instruction == (12,reg,word), f"instruction {j+2}:{i}")
    return receipt


def group(root):
    data, pins = {}, {}
    for name in LAYERS:
        r = json.loads((root/f"{name}.json").read_bytes())
        rows = unpack(r)
        data[name] = inspect(r, name)
        pins[name] = [row[0] for row in rows[r["setup"]:r["stop"]]]
    check(pins["alone"] == pins["fair"] and pins["priority"] == pins["fair"][:len(pins["priority"])],
          "different stimuli")
    check(len(data["priority"]) == 1 and len(data["fair"]) == len(data["alone"]) == 2, "lesson count")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dir", type=Path, nargs="?", default=HERE/"evidence")
    print(json.dumps(group(p.parse_args().dir), indent=2))
