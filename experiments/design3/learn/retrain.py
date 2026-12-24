# SPDX-License-Identifier: Apache-2.0
"""All old/new reply transitions. No CPU intervention for the entire series."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
from random import Random

from phases import arming, replay
from read import BLANK, stations


def path():
    # One Euler circuit. A self-loop represents replacing a value by itself.
    back, stack = [], [0]
    next_edge = {i:list(range(16)) for i in range(16)}
    while stack:
        if next_edge[stack[-1]]:
            stack.append(next_edge[stack[-1]].pop())
        else:
            back.append(stack.pop())
    assert back[0]==back[-1]==0 and len(back)==257
    return back[::-1]


def responses(step):
    # Permutations fixing zero start from the actually uploaded all-zero table.
    return [0] + [((2*k+1)*step) % 16 for k in range(1,16)]


def predict():
    def grant(ask):
        return 200 + 198*((ask-200+197)//198)

    previous, seq = responses(0), path()
    stimulus, signal = [0]*70, [0]*70
    skipped, coverage = set(), [set() for _ in range(16)]
    phase, rearm = Counter(), Counter()
    rng = Random(44)
    for epoch, step in enumerate(seq[1:]):
        start = len(stimulus)
        table = responses(step)
        keys = list(range(16))
        rng.shuffle(keys)
        for k in keys:
            reply = table[k] if k else epoch % 16
            coverage[k].add((previous[k], reply))
            lesson = (reply<<4) | k
            stimulus.extend([lesson|0x8000]*16 + [lesson]*8)
        commit = len(stimulus)
        opportunity = grant(commit+5)
        left, right = opportunity+100, opportunity+199
        skipped.update([left,right])
        phase[opportunity-commit-5] += 1
        assert left+2 >= start and right<commit+410
        stimulus.extend([0xc002]*10 + [2]*400)
        keys = list(range(1,16))
        rng.shuffle(keys)
        # Vary stream length by zero to three clocks, always one clock
        # longer on odd passes. Include every key from both directions.
        queries = keys + keys[::-1] + [7] * (epoch%4)
        stimulus.extend([k*2 for k in queries] + [2]*6)
        finish = len(stimulus)
        final = epoch==255
        if not final:
            stimulus.extend([1]*4 + [0]*410)
            resume = grant(finish+3)
            skipped.update([resume+100, resume+199])
            rearm[(finish+3)%2] += 1
        for n in range(start, len(stimulus)):
            ready = int(n>=left) | (int(n>=right)<<1)
            if n>=finish+3:
                ready = (2 if (n-left)%2==0 else 1) if n==finish+3 else 0
            if n<left+2:
                value = previous[1]
            elif n<finish+3:
                value = table[stimulus[n-3]>>1]
            else:
                value = table[1]
            signal.append(value*16+ready)
        previous = table
    assert all(len(coverage[i])==256 for i in range(1,16))
    assert len(coverage[0])==16 and set(rearm)=={0,1}
    for n in [0, *range(102,len(signal),99)]:
        if n not in skipped:
            signal[n] |= 4
    rows = stations(stimulus,signal,True,True,False)
    assert len(rows)==256
    report = dict(tables=len(rows), pairs=15*256, answers=sum(x["answers"] for x in rows),
                  service=len(signal), phases=len(phase), return_parities=[rearm[0],rearm[1]],
                  first=min(x["both_after"] for x in rows),last=max(x["both_after"] for x in rows),
                  changes_sha256=sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),
                  pin_sha256=sha256(bytes(signal)).hexdigest())
    return stimulus, signal, report


def build():
    pins, out, summary = predict()
    setup = arming()
    tape = bytearray(setup)
    for p, v in zip(pins,out,strict=True):
        tape.extend(pack("<HHBBIHB3x",p|256,0,0,0,0,v<<8,0))
    # Last step returns every key to zero. Read every word, including the
    # instructions that no input should ever be able to change.
    n=len(pins)
    frozen = (3 + (4 if (n-102)%99==0 else 0)) << 8

    def hold(flags=0,addr=0,word=0):
        tape.extend(pack("<HHBBIHB3x",258,0,flags,addr,word,frozen,0))

    hold(2)
    for _ in range(410):
        hold()
    hold(2,27)
    hold()
    for word in BLANK:
        hold(12,28,word)
        hold()
    summary.update(clocks=len(tape)//16,upload=sha256(setup).hexdigest(),sha256=sha256(tape).hexdigest())
    return tape, summary


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sim",type=Path,nargs="+")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    tape,result=build()
    for cmd in args.sim:
        replay(cmd,tape,"retraining")
        print(cmd,len(tape)//16,"matched",flush=True)
    with args.out.open("x") as f:
        print(json.dumps(result,indent=2),file=f)
