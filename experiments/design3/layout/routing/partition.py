# SPDX-License-Identifier: Apache-2.0
"""Use connected groups as *initial* positions for E1 at 49%."""
from argparse import ArgumentParser
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

BEFORE="37ab88dadf50cdf7cddbd6a01ef461ff61f937b82f5f75784dc791bdc77e40f7"
CELLS="c47c436758ae87288324aa1f5a84fcc8faf813bf19df1a400b32258fff4e1219"
SRAM="u_core.u_store.u_sram"
K=8


def checked(path,digest):
    data=path.read_bytes()
    if sha256(data).hexdigest()!=digest:
        raise ValueError(f"Unexpected {path.name}")
    return data.decode()


def graph(before,lef):
    """Each movable cell has weight equal to its width in sites."""
    body=checked(before,BEFORE)
    lib=checked(lef,CELLS)
    sizes={}
    for master,desc in re.findall(r"^MACRO (\S+)\n(.*?)^END \1\s*$",lib,re.M|re.S):
        m=re.search(r" SIZE ([\d.]+) BY 3.78 ;",desc)
        if m:
            sites=Decimal(m[1])/Decimal(".48")
            if int(sites)!=sites:
                raise ValueError("Nonintegral site count")
            sizes[master]=int(sites)
    components=body.split("\nCOMPONENTS ")[1].split("END COMPONENTS")[0]
    cells={c:sizes[m] for c,m in re.findall(r"^    - (\S+) (\S+) ;$",components,re.M)}
    nodes={name:i for i,name in enumerate(cells,1)}
    if len(nodes)!=31552 or SRAM in nodes or components.count(" + FIXED ")!=1:
        raise ValueError("Unexpected cells")
    # Pad terminals and the SRAM are all at the left. Node zero is
    # their common anchor during ordering only, never a movable cell.
    edges=[]
    for edge in body.split("\nNETS ")[1].split("END NETS")[0].split("    - ")[1:]:
        pins=re.findall(r"\( (\S+) \S+ \)",edge)
        if not pins:
            raise ValueError("Missing terminals")
        edges.append(tuple(sorted({0 if p in ("PIN",SRAM) else nodes[p] for p in pins})))
    if len(edges)!=31587:
        raise ValueError("Unexpected net count")
    return cells,edges


def hypergraph(cells,edges):
    free=[tuple(i for i in edge if i) for edge in edges]
    lines=[" ".join(map(str,e)) for e in free if len(e)>1]
    return "\n".join([f"{len(lines)} {len(cells)} 10",*lines,*map(str,cells.values())])+"\n"


def order(groups,k):
    """Minimize peak cut first and then summed cuts among all group orders."""
    stop=(1<<k)-1
    counts={mask:sum(n for edge,n in groups.items() if edge & mask and edge & ~mask)
            for mask in range(1,stop+1)}
    counts[0]=0
    def next_steps(mask):
        for i in range(k):
            if mask & (1<<i):
                yield mask^(1<<i),i
    peak={0:0}
    for mask in range(1,stop+1):
        peak[mask]=max(counts[mask],min(peak[p] for p,_ in next_steps(mask)))
    best={0:(0,())}
    for mask in range(1,stop+1):
        if peak[mask]<=peak[stop]:
            best[mask]=min((counts[mask]+best[p][0],(i,*best[p][1]))
                           for p,i in next_steps(mask) if p in best)
    _,sequence=best[stop]
    return list(sequence),[counts[sum(1<<i for i in sequence[j:])] for j in range(k)]


def boundaries(edges,labels):
    index=[K,*labels]
    groups=Counter(sum(1<<i for i in set(index[j] for j in e)) for e in edges)
    return order(groups,K)


def start(cells,edges,solution,rebalance=False):
    labels=[int(n) for n in solution.splitlines()]
    if len(labels)!=len(cells) or set(labels)!=set(range(K)):
        raise ValueError("Incomplete partition")
    changes={}
    if rebalance:
        if __package__:
            from .balance import balance
        else:
            from balance import balance
        sequence,cuts=boundaries(edges,labels)
        labels,summary=balance(cells,edges,labels,sequence)
        changes["balance"]=dict(order=sequence,cuts=cuts,**summary)
    sizes=[0]*K
    for (name,w),bin_id in zip(cells.items(),labels,strict=True):
        sizes[bin_id]+=w
    if min(sizes)*K<0.9*sum(sizes) or max(sizes)*K>1.1*sum(sizes):
        raise ValueError("Unbalanced partition")
    sequence,cuts=boundaries(edges,labels)
    # Centroids of equal-area vertical bands. The SRAM blocks most of
    # the lower left quadrant of the first band. Keep that seed above it.
    x=[0]*K
    y=[355320]*K
    for n,i in enumerate(sequence):
        x[i]=218000 if n==0 else 120000+(2*n+1)*100000
        if n==0:
            y[i]=481000
    info=dict(groups=K,order=sequence,sites=sizes,cuts=cuts,x=x,y=y,
              input_def=BEFORE,input_lef=CELLS,edges=len(edges),cells=len(cells),**changes)
    return info,"".join(f"{name} {x[i]} {y[i]}\n" for name,i in zip(cells,labels,strict=True))


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("original",type=Path,help="Dev4 OpenROAD.GlobalPlacement directory")
    p.add_argument("out",type=Path)
    p.add_argument("--solve",action="store_true")
    p.add_argument("--balance",action="store_true",help="Rebalance adjacent groups first")
    a=p.parse_args()
    before=Path(json.loads((a.original/"state_in.json").read_bytes())["def"])
    cell_lef,=json.loads((a.original/"config.json").read_bytes())["CELL_LEFS"]
    cells,edges=graph(before,Path(cell_lef))
    data=hypergraph(cells,edges).encode()
    path=a.out/"input.hgr"
    if not a.solve:
        with path.open("xb") as f:
            f.write(data)
        print(data.splitlines()[0].decode(),sum(cells.values()))
        return
    if path.read_bytes()!=data:
        raise ValueError("Unexpected partition input")
    answer=(a.out/f"input.hgr.part.{K}").read_bytes()
    report,seeds=start(cells,edges,answer.decode(),a.balance)
    report.update(input=sha256(data).hexdigest(),answer=sha256(answer).hexdigest(),
                  seed=sha256(seeds.encode()).hexdigest())
    with (a.out/"seed.txt").open("x") as f:
        f.write(seeds)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
