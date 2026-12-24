# SPDX-License-Identifier: Apache-2.0
"""No decoded packets on the path between the two chips."""
from random import Random

from round_trip import EXAMPLES, transfer


def test_lost_ack():
    row = transfer(lambda: map(bytes.fromhex, EXAMPLES))
    assert row["dropped_ack_clocks"] == 77
    replies = row["transactions"]
    assert [r["reply"] for r in replies] == ["NAK", "DATA0", "DATA0", "NAK", "DATA1"]
    assert replies[1]["data"] == replies[2]["data"] == EXAMPLES[0]
    assert replies[4]["data"] == EXAMPLES[1]
    assert [i for i, r in enumerate(replies) if "ethernet_enable" in r] == [1, 4]


def test_no_loss():
    rng = Random(84)
    row = transfer(lambda: [rng.randbytes(8), rng.randbytes(8)], lose=False)
    assert not row["dropped_ack_clocks"]
    replies = row["transactions"]
    assert [r["reply"] for r in replies] == ["NAK", "DATA0", "NAK", "NAK", "DATA1"]
    assert [i for i, r in enumerate(replies) if "ethernet_enable" in r] == [1, 4]
