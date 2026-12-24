# SPDX-License-Identifier: Apache-2.0
"""Cross-check small orders by enumeration, including one fixed left endpoint."""
from collections import Counter
from itertools import permutations
import pytest

from routing import partition,router_place,place_read


def cuts(hist,order):
    left={len(order)}
    result=[]
    for i in order:
        result.append(sum(n for edge,n in hist.items()
                          if set(edge)&left and set(edge)-left))
        left.add(i)
    return result


@pytest.mark.parametrize("k",range(1,7))
def test_order(k):
    h=Counter({(i,j):(5*i+7*j+1)%9 for i in range(k) for j in range(i,k+1)})
    h[tuple(range(k+1))]+=2
    h[tuple(range(k))]+=7
    order,counts=partition.order({sum(1<<n for n in edge):v for edge,v in h.items()},k)
    assert counts==cuts(h,order)
    best=min((max(c),sum(c),seq) for seq in permutations(range(k)) for c in (cuts(h,seq),))
    assert (max(counts),sum(counts),tuple(order))==best


def test_anchored_hypergraph():
    cells={str(i):i for i in range(1,5)}
    edges=[(0,1),(0,3,4),(3,),(1,2,4)]
    assert partition.hypergraph(cells,edges)=="2 4 10\n3 4\n1 2 4\n1\n2\n3\n4\n"


def test_each_name_exactly_once():
    cells={"cell"+str(i):1 for i in range(8)}
    edges=[(i,i+1) for i in range(8)]
    labels="\n".join(map(str,range(8)))
    info,data=partition.start(cells,edges,labels)
    assert info["order"]==list(range(8)) and info["cuts"]==[1]*8
    assert [line.split()[0] for line in data.splitlines()]==list(cells)
    for changed in (labels[:-1],labels+"\n0",labels.replace("1","0")):
        with pytest.raises(ValueError):
            partition.start(cells,edges,changed)
    with pytest.raises(ValueError):
        partition.start(cells|{"cell1":14},edges,labels)


def test_seed_is_an_alternate_initial_point_only():
    with pytest.raises(ValueError):
        router_place.script(router_place.LINE,257,True)
    cmd="+ global_placement -density 0.49 -timing_driven -routability_driven -skip_initial_place"
    with pytest.raises(ValueError):
        place_read.router_feedback(cmd)
    assert not place_read.router_feedback("Mimic placed 31552 movable seeds with one fixed SRAM\n"+cmd)
