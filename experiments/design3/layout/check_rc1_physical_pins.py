# SPDX-License-Identifier: Apache-2.0
"""Check physical contact without assuming that every shape on a named pin joins."""
from rc1.pin_paths import through_pins

CELLS = {(0,0,1):1,(1,0,1):2}
X,Y = [0,10,20],[0,10]


def check(pins,expected):
    count,proof = through_pins(CELLS,pins,X,Y)
    assert count==expected
    assert len(proof)==2-expected


def test_join_only_on_one_continuous_pin():
    check({"p":[(1,[7,2,13,6])]},1)
    check({"p":[(1,[6,2,10,5]),(1,[10,2,15,7])]},1)
    check({"p":[(1,[6,2,10,5]),(1,[10,5,15,7])]},2)
    check({"p":[(1,[6,2,9,5]),(1,[11,2,15,7])]},2)
    check({"p":[(1,[6,2,10,6])],"q":[(1,[10,2,15,7])]},2)
    check({"p":[(2,[7,2,13,6])]},2)
    check({"p":[(1,[7,2,10,6])]},2)
    check({},2)
