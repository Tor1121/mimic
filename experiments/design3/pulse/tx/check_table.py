# SPDX-License-Identifier: Apache-2.0
"""The position sum implements the byte recurrence on all 128-bit inputs."""
from hashlib import sha256
from itertools import product

from driver import advance, contribution, term
from read_wire import check_value


def test_id_selection():
    def draw(i):
        return 1+int.from_bytes(sha256(f"4b:pxx1:{i}".encode()).digest(),"big")%63
    assert [draw(i) for i in range(3)]==[55,22,62]


def test_every_term_and_pair():
    table = [term(i) for i in range(256)]
    assert table[0]==0 and table==[check_value(bytes([x])) for x in range(256)]
    for x,y in product(range(256),repeat=2):
        assert table[x^y]==table[x]^table[y]


def test_every_position():
    terms = contribution()
    assert len(terms)==512
    for after,nibble in product(range(32),range(16)):
        body = (nibble << (4*after)).to_bytes(16,"big")
        total = 0
        for b in body:
            total = advance(total,b)
        assert terms[after*16+nibble]==total==check_value(body)


def test_xor_accumulator():
    # For one update with polynomial 1, the next register is a rotation
    # with the entering bit XORed into the old high bit. Check the linear
    # map on all 32 basis vectors of (old register, new word).
    for i in range(32):
        value,word = divmod(1<<i,65536)
        original = value
        for bit in range(15,-1,-1):
            feedback = (value>>15)^((word>>bit)&1)
            value = ((value<<1)&65535)|feedback
        assert value==original^word
