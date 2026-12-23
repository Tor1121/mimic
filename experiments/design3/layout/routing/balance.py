# SPDX-License-Identifier: Apache-2.0
"""Rebalance adjacent placement seeds without changing nets or cell widths."""
from collections import Counter
import heapq


def balance(cells,edges,labels,sequence):
    """Move cells across a single boundary at a time. Node zero is fixed left."""
    k=len(sequence)
    if (sorted(sequence)!=list(range(k)) or not k or k%2 or len(labels)!=len(cells)
            or set(labels)!=set(sequence) or any(v<=0 for v in cells.values())):
        raise ValueError("Expected an even number of complete groups")
    sites=[0,*cells.values()]
    owner=[k,*labels]
    total=sum(sites)
    sizes=[0]*k
    for i,w in enumerate(sites[1:],1):
        sizes[owner[i]]+=w
    before=sizes.copy()
    # Keep some margin inside the 10% admission check.
    low=(92*total+100*k-1)//(100*k)
    high=(108*total)//(100*k)
    pins=[[] for _ in owner]
    for j,edge in enumerate(edges):
        for v in edge:
            pins[v].append(j)
    count=Counter()
    for mid in range(1,k,2):
        a,b=sequence[mid-1:mid+1]
        src,dst=(a,b) if sizes[a]>sizes[b] else (b,a)
        if sizes[src]<=high and sizes[dst]>=low:
            continue
        if not 2*low<=sizes[src]+sizes[dst]<=2*high:
            raise ValueError("Cannot balance this pair")
        # Split all edge terminals by side. Moving to the neighbouring
        # group changes the number of crossing nets here and nowhere else.
        side=set(sequence[:mid])|{k}
        left=src in side
        n=[sum((owner[v] in side)==left for v in edge) for edge in edges]
        at=[sum(owner[v]==dst for v in edge) for edge in edges]
        queue=[]
        def priority(v):
            # A move splits a net previously wholly on the source side.
            # Moving the last terminal to the far side closes a crossing.
            delta=sum((n[j]==len(edges[j]))-(n[j]==1) for j in pins[v])
            attached=sum(at[j]>0 for j in pins[v])
            return delta,-attached,-sites[v],v
        for v,i in enumerate(owner):
            if i==src:
                heapq.heappush(queue,priority(v))
        while sizes[src]>high or sizes[dst]<low:
            if not queue:
                raise ValueError("No legal move between adjacent bands")
            move=heapq.heappop(queue)
            v=move[-1]
            if (owner[v]!=src or move!=priority(v) or sizes[src]-sites[v]<low
                    or sizes[dst]+sites[v]>high):
                continue
            owner[v]=dst
            count[f"{src} to {dst}"]+=1
            sizes[src]-=sites[v]
            sizes[dst]+=sites[v]
            changed=set()
            for j in pins[v]:
                if n[j] in (2,len(edges[j])) or not at[j]:
                    changed.update(edges[j])
                n[j]-=1
                at[j]+=1
            for u in changed:
                if owner[u]==src:
                    heapq.heappush(queue,priority(u))
    if not low<=min(sizes)<=max(sizes)<=high or sum(sizes)!=total:
        raise ValueError("Incorrect area after balancing")
    return owner[1:],dict(before=before,after=sizes,moved=dict(count))
