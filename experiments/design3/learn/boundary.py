# SPDX-License-Identifier: Apache-2.0
"""Show exactly what a listener loses by starting early or presenting key zero."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import pack_into, unpack_from

from read import HERE, inspect, raw_tape
from phases import replay


def cases():
    data = json.loads((HERE/"evidence/fair.json").read_bytes())
    first, second = inspect(data, "fair")
    setup = data["setup"]
    tape = raw_tape(data)
    left, right = first["ready"]
    start = first["commit"]+410
    assert (left,right,start)==(696,795,840) and second["commit"]==2305
    assert first["table"][:2]=="4f"

    def position(t):
        return (setup+t)*16

    def reply(raw,t,old,new):
        pos = position(t)+11
        assert (raw[pos]>>4)==old
        raw[pos] ^= (old^new)<<4

    # One key while only SM2 is ready, at each phase of its dispatch loop.
    for offset in (0,1):
        t=left+offset
        lost = bytearray(tape)
        assert lost[position(t)]==2
        lost[position(t)]=4
        honored=bytearray(lost)
        # Only one responder is active. A real update is held for
        # both clocks until the next SET by that same machine.
        reply(honored,t+3,4,15)
        reply(honored,t+4,4,15)
        good,bad = (honored,lost) if offset else (lost,honored)
        yield "one-ready-"+str(offset),t,t+3,good,bad

    # Use zero where a 2 would have changed the output. Entry 0 raises
    # ready again and leaves the preceding 4 on the reply pins.
    t=start+3
    skipped=bytearray(tape)
    assert skipped[position(t)]==4
    skipped[position(t)] = 0
    correct = bytearray(skipped)
    reply(correct,t+3,15,4)
    yield "zero-key",t,t+3,correct,skipped

    # One bit of the code changes. Fetch the known reply page again
    # instead of the teaching page. The inputs of both sessions and
    # all expected waveforms stay fixed, including the first 901 replies.
    missed=bytearray(tape[:16*data["stop"]])
    slot, = [i for i in range(setup)
             if unpack_from("<BBI",tape,16*i+4)==(2,28,0xb803)]
    pack_into("<I",missed,16*slot+6,0xb003)
    assert sum((a^b).bit_count() for a,b in zip(tape,missed))==1
    # The first affected slot is the missing worker beat after rearm.
    # Both rearm grants take consecutive slots after SM1 retires.
    request=start+first["queries"]+6+3
    grant=200+198*((request-200+197)//198)
    assert request==1750 and grant==1784
    yield "return-to-zero",slot-setup,grant+100,tape,missed


def check(simulators):
    rows = []
    for name,t,when,correct,broken in cases():
        for cmd in simulators:
            replay(cmd,correct,name)
            replay(cmd,broken,name,when+485)
        rows.append(dict(case=name,change=t,wrong=when,correct_sha256=sha256(correct).hexdigest(),
                         wrong_sha256=sha256(broken).hexdigest()))
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("sim",type=Path,nargs="+")
    args=p.parse_args()
    print(json.dumps(check(args.sim),indent=2))
