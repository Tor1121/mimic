# SPDX-License-Identifier: Apache-2.0
"""Stimuli for either the direct or serialized package setup. Pure Python."""
from hashlib import sha256
from random import Random

N = 15
BAND = 31
IDLE = 1<<8
STAMP = 1<<6
TRIGGER = 1<<7
START = 50
PITCH = 112
FIRST = START + PITCH*N
GAP = 700
ORDER = (9,1,15,2,5,3,14,12,4,8,11,7,6,13,10,7,7,1)


def spi(port, payload, phase=0):
    """Mode 0. The single-line command selects one narrow four-line FIFO."""
    assert 0<=port<4 and 1<=len(payload)<=3
    cmd=0xa6+(port<<4)
    stream=[(cmd>>i)&1 for i in reversed(range(8))]
    for b in payload:
        stream.extend([b>>4,b&15])
    # Place a transition on either of two successive low samples.
    words=[0]*(1+phase)
    for x in stream:
        words.extend([2*x,2*x+1])
    words.extend([0]*(BAND-len(words)))
    assert len(words)==BAND
    return words


def book(seed, width):
    rng=Random(seed)
    if width==4:
        return [[rng.randrange(16) for _ in range(BAND)] for i in range(N)]
    assert width==5
    return [spi(i%4,bytes(rng.randrange(256) for _ in range(i%3+1)),i%2) for i in range(N)]


def exercise(data, order=ORDER):
    assert len(data)==N and min(order)>0 and max(order)<=N
    levels=[IDLE]*START
    for row in data:
        assert len(row)==BAND and min(row)>=0 and max(row)<32
        levels += [IDLE|STAMP]*2
        for value in row:
            levels.extend([IDLE|(value<<11)]*3)
        levels += [IDLE]*(PITCH-2-BAND*3)
    assert len(levels)==FIRST
    for k in order:
        levels += [IDLE|TRIGGER|((16+k)<<11)]*14+[IDLE]*(GAP-14)
    return levels
