# SPDX-License-Identifier: Apache-2.0
"""Graph examples for the disconnected guide readback."""
from rc1.topology import regions


def test_one_wrong_axis_breaks_a_link():
    horizontal_m2 = (2,2,0,0,20,10)
    guides = [(1,2,0,0,10,10), (1,2,10,0,20,10)]
    assert len(set(regions(guides+[horizontal_m2],10,False).values()))==1
    assert len(set(regions(guides+[horizontal_m2],10).values()))==2
    option = [(3,3,0,0,20,10),(2,3,0,0,10,10),(2,3,10,0,20,10)]
    assert len(set(regions(guides+option,10).values()))==1
    for i in range(3):
        graph = regions(guides+option[:i]+option[i+1:],10)
        assert graph[(0,0,1)]!=graph[(10,0,1)]


def test_vertical_and_horizontal_segments():
    up = [(4,4,0,0,10,30)]
    across = [(3,3,0,20,40,30)]
    assert len(set(regions(up+across,10).values()))==2
    assert len(set(regions(up+across+[(3,4,0,20,10,30)],10).values()))==1
