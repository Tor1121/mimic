# SPDX-License-Identifier: Apache-2.0
"""Check cuts independently, including the fixed terminals and the cost of area balance."""
from collections import Counter
import gzip
import json
import random

import pytest

from routing import refine as r


def direct(groups,edges,k):
    return [sum(any(groups[v]<=j for v in e) and any(groups[v]>j for v in e) for e in edges)
            for j in range(k)]


def legal_exchange(initial, edges, weights, k, j):
    """Small exhaustive reference. Recount all nets for each possible next move."""
    group=initial[:]
    best=initial[:]
    base=direct(group,edges,k)[j]
    optimum=None
    unlocked={i for i,g in enumerate(group) if g in (j,j+1)}
    n=0
    while unlocked:
        choices=[]
        for v in unlocked:
            trial=group[:]
            trial[v]=j if group[v]>j else j+1
            sites=[sum(w for w,g in zip(weights,trial) if g==i) for i in range(1,k+1)]
            if not all(92*sum(weights)<=100*k*x<=108*sum(weights) for x in sites):
                continue
            count=direct(trial,edges,k)[j]
            choices.append((count,abs(sites[j-1]-sites[j]),v,trial))
        if not choices:
            break
        count,imbalance,v,group=min(choices)
        unlocked.remove(v)
        n+=1
        if count<base and (optimum is None or (count,imbalance,n)<optimum):
            best=group[:]
            optimum=(count,imbalance,n)
    return best


def test_two_unequal_sides():
    groups=[0]+[1]*20+[2]*20
    edges=[(0,i) for i in range(1,20)]+[(0,21)]+[(20,i) for i in range(22,41)]
    sweep=r.improve([0]+[1]*40,edges,groups,2,5)
    assert sweep[0]==dict(sites=[20,20],cuts=[20,0],moves=[[1,2,-20]])
    assert groups[20:22]==[2,1]
    assert len(sweep)==2 and sweep[-1]["moves"]==[[1,0,0]]


@pytest.mark.parametrize("seed",range(4))
def test_exhaustive_moves(seed):
    rng=random.Random(seed)
    groups=[0]+[g for g in range(1,4) for _ in range(10)]
    weights=[0]+[2,3,4,5,6]*6
    edges=[rng.sample(range(len(groups)),rng.randint(1,6)) for _ in range(42)]
    cuts=direct(groups,edges,3)
    assert r.boundaries(groups,edges,3)==cuts
    expected=groups[:]
    for j in sorted((1,2),key=lambda i:(-cuts[i],i)):
        expected=legal_exchange(expected,edges,weights,3,j)
    report,=r.improve(weights,edges,groups,3,1)
    assert groups==expected and report["cuts"]==direct(expected,edges,3)


def test_broken_inputs():
    groups=[0,1,1,2,2]
    with pytest.raises(ValueError,match="fixed anchor"):
        r.improve([1,1,1,1,1],[],groups,2,1)
    for bad in ((0,0),(),(5,3),(-1,3)):
        with pytest.raises(ValueError,match="Invalid net"):
            r.improve([0,1,1,1,1],[bad],groups,2,1)
    with pytest.raises(ValueError,match="Initial areas"):
        r.improve([0,1,1,2,3],[],groups,2,1)


def test_saved_answer():
    load=lambda key:json.loads((r.ROOT/("e1-49-"+key+".json")).read_bytes())
    baseline=load("bands")
    saved=load("refine8-sweeps")
    result=load("refine8-seeds")
    raw=gzip.decompress((r.ROOT/"e1-49-refine8.part.gz").read_bytes())
    assert r.digest(raw)==result["answer"]=="ae21a5244c544d7425958fa50216f5f2f862bc3316755a73d0a3d50c8bb157a9"
    assert result["seed"]=="ad616c0e0e7867544ccc0b26d4856b8037a5407c0141082ffd49acb2bee3b2a7"
    groups=Counter(map(int,raw.splitlines()))
    assert set(groups)==set(range(8)) and sum(groups.values())==31552
    for key in ("input","input_def","input_lef","edges","cells","groups"):
        assert baseline[key]==result[key]
    assert result["order"]==list(range(8))
    for key in ("x","y"):
        assert result[key]==[baseline[key][i] for i in baseline["order"]]
    cuts=saved["first"][:]
    assert cuts==baseline["cuts"] and max(cuts)==1058 and sum(cuts)==5351
    for row in saved["sweeps"]:
        assert sorted(j for j,_,_ in row["moves"])==list(range(1,8))
        for j,n,change in row["moves"]:
            assert (n==change==0) or (n>0 and change<0)
            cuts[j]+=change
        assert cuts==row["cuts"]
        assert sum(row["sites"])==266137
        assert all(92*266137<=800*s<=108*266137 for s in row["sites"])
    assert row["sites"]==result["sites"]
    assert len(saved["sweeps"])==6 and all(n==0 for _,n,_ in row["moves"])
    assert cuts==result["cuts"] and max(cuts)==862 and sum(cuts)==4609
