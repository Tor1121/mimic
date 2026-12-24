# SPDX-License-Identifier: Apache-2.0
"""Compare first-pass DRT markers with actual Metal3 grid pressure on that input."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from reopen import archives
from restore import load, one, digest, require
from routing import iterations, marker_grid, metal3


def grid(data):
    stats = metal3.read_map(data)
    diff = {}
    for y,(cap,use) in enumerate(zip(data["capacity"],data["usage"],strict=True)):
        for x,(c,u) in enumerate(zip(cap,use,strict=True)):
            diff[x,y] = max(0,u-c)
    require(sum(diff.values())==stats["sum"], "Wrong grid orientation")
    return diff


def bands(diff):
    """Use the marker's centre. The neighbourhood includes the eight adjacent cells."""
    def label(x,y):
        if diff[x,y]:
            return "over"
        if any(diff.get((i,j),0) for i in range(x-1,x+2) for j in range(y-1,y+2)):
            return "adjacent"
        return "other"
    return {pos:label(*pos) for pos in diff}


def trace(tags,markers,prior):
    counts,repeat,by_layer = Counter(),Counter(),{}
    x_area,y_area = Counter(),Counter()
    common = Counter() if prior is None else prior & markers
    for key,n in markers.items():
        layer,_,box,_ = key
        x,y = marker_grid.grid_cell(box)
        label = tags[x,y]
        counts[label] += n
        by_layer.setdefault(layer,Counter())[label] += n
        repeat[label] += common[key]
        x_area[x//10] += n
        y_area[y//10] += n
    require(counts.total()==markers.total() and repeat.total()==common.total(), "Lost markers")
    return dict(bands=counts,by_layer=by_layer,identical=repeat if prior is not None else None,
                x_bins=x_area,y_bins=y_area)


def measure(maps, diagnostics):
    """Compare only the initial invocation, before any antenna rerouting or timing edits."""
    diff = grid(maps)
    tags = bands(diff)
    summary = dict(odb=maps["odb"],grid=Counter(tags.values()),peak=0,excess=0,
                   scope="First invocation only",samples=[])
    summary.update(peak=max(diff.values()),excess=sum(diff.values()))
    tar = list(diagnostics.rglob("periodic-markers.tar.gz"))
    if not tar:
        return dict(summary,missing="No periodic archive")
    archive, = tar
    samples = {n:raw for (s,a,n),raw in marker_grid.members(archive) if s=="probe" and a==0}
    if not samples:
        return dict(summary,missing="No periodic reports for the initial invocation")
    log, = (diagnostics/"chip/runs/wokwi").glob(
        "*-project-repairrouting/tmp*/runs/wokwi/01-openroad-detailedrouting/openroad-detailedrouting.log")
    summary.update(log=digest(log),archive=digest(archive))
    rows = {r["iteration"]:r for r in iterations.read(log.read_text())[0]}
    prior = None
    last = None
    for n,raw in sorted(samples.items()):
        info,markers = marker_grid.compare(raw,rows[n])
        entry = dict(iteration=n, count=info.get("count"), status=info["status"])
        if markers is not None:
            entry.update(trace(tags,markers,prior),prior=last)
            last,prior = n,markers
        summary["samples"].append(entry)
    return summary


def concise(r):
    print("CROWD",json.dumps({k:v for k,v in r.items() if k!="samples"}))
    for entry in r["samples"]:
        print("BANDS",json.dumps({k:v for k,v in entry.items() if k not in ("by_layer","x_bins","y_bins")}))
    measured = [s for s in r["samples"] if "by_layer" in s]
    if measured:
        print("REGIONS",json.dumps(measured[-1]))


def main(manifest, placement, saved, dest):
    rows = load(manifest)["archives"]
    inventory = archives.validate(rows)
    require(set(inventory)=={"d3-e1-49-reports","d3-e1-49-diagnostics"},"Wrong reports")
    actual = archives.validate(load(placement))
    require(set(actual)=={"d3-e1-49-reports","d3-placement-e1-49","d3-e1-49-capture"}
            and inventory["d3-e1-49-reports"]==actual["d3-e1-49-reports"] and
            len({(v["run"],v["head"]) for v in [*rows,*actual.values()]})==1,
            "Pressure and markers are from different builds")
    receipt = load(one(saved/"d3-e1-49-reports","stage.txt").parent/"repair.json")["state_in"]["odb"]
    maps = load(dest/"metal3.json")
    require(receipt==maps["odb"]==digest(saved/"d3-e1-49-capture/before.odb"),"Different guide database")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"diagnostics"
        key = "d3-e1-49-diagnostics"
        archives.restore(rows,root,[key],Path.cwd(),True)
        result = measure(maps,root/key)
    concise(result)
    with (dest/"marker-bands.json").open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("manifest","placement","saved","dest"):
        p.add_argument(k,type=Path)
    main(**vars(p.parse_args()))
