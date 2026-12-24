# SPDX-License-Identifier: Apache-2.0
"""Try exchanges across adjacent group boundaries on the archived placement graph."""
from argparse import ArgumentParser
from collections import defaultdict
import gzip
from hashlib import sha256
import heapq
import json
from pathlib import Path

if __package__:
    from . import balance, partition
else:
    import balance, partition

ROOT = Path(__file__).resolve().parent


def limits(weights,k):
    """Eight percent area tolerance, rounded inward to a whole site."""
    return (92*sum(weights)+100*k-1)//(100*k), (108*sum(weights))//(100*k)


def boundaries(owner,edges,k):
    """Groups are numbered left to right. The fixed terminals are group zero."""
    diff = [0]*(k+1)
    for edge in edges:
        sides = [owner[i] for i in edge]
        diff[min(sides)] += 1
        diff[max(sides)] -= 1
    out = [diff[0]]
    for i in range(1,k):
        out.append(out[-1]+diff[i])
    return out


def areas(owner,weights,k):
    counts = [0]*(k+1)
    for i,w in enumerate(weights):
        counts[owner[i]] += w
    if counts[0]:
        raise ValueError("Cell assigned to the fixed anchor")
    return counts[1:]


def exchange(owner, weights, edges, pins, k, j):
    """Move each cell at most once across boundary j. Keep the best improving prefix."""
    low,high = limits(weights,k)
    left_area,right_area = areas(owner,weights,k)[j-1:j+1]
    total = left_area+right_area
    lo,hi = max(low,total-high), min(high,total-low)
    if not lo<=left_area<=hi:
        raise ValueError("Initial areas violate tolerance")
    unlocked = {i for i,c in enumerate(owner) if c in (j,j+1)}
    incident = {eid for i in unlocked for eid in pins[i]}
    left = {eid:sum(owner[v]<=j for v in edges[eid]) for eid in incident}
    options = defaultdict(list)

    def score(v):
        # Opening a crossing costs one. Removing the last pin on a side saves one.
        delta = 0
        for eid in pins[v]:
            length = len(edges[eid])
            n = left[eid] if owner[v]==j else length-left[eid]
            delta += int(n==length)-int(n==1)
        return delta

    def enqueue(v):
        jump = weights[v] if owner[v]>j else -weights[v]
        heapq.heappush(options[jump],(score(v),v))

    for v in unlocked:
        enqueue(v)
    best = (0,abs(left_area-right_area),0)
    cost = 0
    moves = []
    while unlocked:
        choices = []
        for jump,heap in options.items():
            if not lo<=left_area+jump<=hi:
                continue
            while heap:
                delta,v = heap[0]
                if v in unlocked and score(v)==delta:
                    choices.append((delta,abs(2*(left_area+jump)-total),v,jump))
                    break
                heapq.heappop(heap)
        if not choices:
            break
        delta,imbalance,v,jump = min(choices)
        unlocked.remove(v)
        owner[v] = 2*j+1-owner[v]
        moves.append(v)
        left_area += jump
        affected = set()
        for eid in pins[v]:
            old = left[eid]
            new = old+(1 if jump>0 else -1)
            left[eid] = new
            # Other scores can only change at 0 or 1 pins on either side.
            if min(old,new)<2 or max(old,new)>len(edges[eid])-2:
                affected.update(edges[eid])
        for u in affected & unlocked:
            enqueue(u)
        cost += delta
        if cost<0:
            best = min(best,(cost,imbalance,len(moves)))
        if len(moves)-best[2]>=500:
            break
    for v in moves[best[2]:]:
        owner[v] = 2*j+1-owner[v]
    return best[0],best[2]


def improve(weights,edges,owner,k,rounds):
    if (len(weights)!=len(owner) or weights[0]!=0 or owner[0]!=0 or
            set(owner[1:])!=set(range(1,k+1)) or min(weights[1:])<=0):
        raise ValueError("Expected complete groups and one fixed anchor")
    pins = [[] for _ in owner]
    for eid,edge in enumerate(edges):
        if not edge or len(edge)!=len(set(edge)) or not 0<=min(edge)<=max(edge)<len(owner):
            raise ValueError("Invalid net")
        for i in edge:
            pins[i].append(eid)
    low,high = limits(weights,k)
    stats = []
    for _ in range(rounds):
        start = boundaries(owner,edges,k)
        target = start[:]
        moves = []
        for j in sorted(range(1,k), key=lambda i:(-start[i],i)):
            delta,n = exchange(owner,weights,edges,pins,k,j)
            target[j] += delta
            moves.append([j,n,delta])
            if delta>0 or target!=boundaries(owner,edges,k):
                raise ValueError("Wrong cut update")
        sizes = areas(owner,weights,k)
        if not low<=min(sizes)<=max(sizes)<=high:
            raise ValueError("Area outside tolerance")
        stats.append(dict(cuts=target,sites=sizes,moves=moves))
        if target==start:
            break
    return stats


def digest(data):
    return sha256(data).hexdigest()


def run(before,lef,out):
    cells,edges = partition.graph(before,lef)
    prior = json.loads((ROOT/"e1-49-bands.json").read_bytes())
    answer = gzip.decompress((ROOT/"e1-49-bands.part.gz").read_bytes())
    raw = list(map(int,answer.splitlines()))
    labels,_ = balance.balance(cells,edges,raw,partition.boundaries(edges,raw)[0])
    order,initial = partition.boundaries(edges,labels)
    hgr = digest(partition.hypergraph(cells,edges).encode())
    if (order!=prior["order"] or initial!=prior["cuts"] or hgr!=prior["input"]
            or digest(answer)!=prior["answer"]):
        raise ValueError("Wrong initial graph or solution")
    owner = [0]+[1+order.index(x) for x in labels]
    weights = [0,*cells.values()]
    k = prior["groups"]
    if boundaries(owner,edges,k)!=initial or areas(owner,weights,k)!=[prior["sites"][i] for i in order]:
        raise ValueError("Wrong initial order")
    first = owner[:]
    stats = improve(weights,edges,owner,k,12)
    result = "".join(str(v-1)+"\n" for v in owner[1:])
    info,seed = partition.start(cells,edges,result)
    if info["order"]!=list(range(k)) or info["cuts"]!=stats[-1]["cuts"]:
        raise ValueError("Independent ordering disagrees")
    info.update(input=hgr,answer=digest(result.encode()),seed=digest(seed.encode()))
    out.mkdir()
    (out/"groups.gz").write_bytes(gzip.compress(result.encode(),mtime=0))
    (out/"results.json").write_text(json.dumps(dict(first=initial,sweeps=stats),indent=2)+"\n")
    (out/"seed.json").write_text(json.dumps(info,indent=2)+"\n")
    (out/"seed.txt").write_text(seed)
    print(sum(u!=v for u,v in zip(first,owner)),"different starts",initial,info["cuts"])


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("before",type=Path)
    p.add_argument("lef",type=Path)
    p.add_argument("out",type=Path)
    a = p.parse_args()
    run(a.before,a.lef,a.out)
