# SPDX-License-Identifier: Apache-2.0
"""Locate periodic DRT markers only when both parts of the router log agree."""
from argparse import ArgumentParser
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import tarfile

if __package__:
    from . import iterations, save_markers
else:
    import iterations
    import save_markers


# Dimensions in database units. The last grid cell includes the remainder.
DIE = (1724160, 710640)
GRID = (239, 98)
STEP = 7200
COORD = r"(\d+\.\d{3})0"
BOX = re.compile(rf"\tbbox = \({COORD}, {COORD}\) - \({COORD}, {COORD}\) on Layer (\w+)")
NAMES = {"Cut Short":"Short", "Lef58SpacingEndOfLine":"EOL",
         "Lef58CutSpacingTable":"CutSpcTbl", "Lef58EolKeepOut":"eolKeepOut"}


def records(raw):
    """OpenDB writeTR uses four decimal places in µm. E1 has 1,000 DBU/µm."""
    if raw and not raw.endswith(b"\n"):
        raise ValueError("Unterminated marker file")
    lines = iter(raw.decode().splitlines())
    for title in lines:
        if not title.startswith("violation type: ") or not title[16:]:
            raise ValueError("Missing marker type")
        source = next(lines, "")
        if not source.startswith("\tsrcs:"):
            raise ValueError("Missing sources")
        box = next(lines, "")
        if box.startswith("\tcomment: "):
            box = next(lines, "")
        m = BOX.fullmatch(box)
        if not m or m[5] not in iterations.LAYERS:
            raise ValueError("Bad marker box or layer")
        rect = tuple(int(x.replace(".", "")) for x in m.groups()[:4])
        x, y, u, v = rect
        if not (0 <= x <= u <= DIE[0] and 0 <= y <= v <= DIE[1]):
            raise ValueError("Marker outside die")
        # Sources form a set in OpenDB. Do not merge different source sets.
        yield m[5], title[16:], rect, tuple(sorted(source.split()[1:]))


def grid_cell(rect):
    return tuple(min((a+b)//(2*STEP), n-1) for a,b,n in zip(rect[:2],rect[2:],GRID,strict=True))


def compare(raw, row, prior=None):
    """Incomplete or capped reports cannot establish a hotspot."""
    if "count" not in row:
        return dict(status="no completed iteration"), None
    markers = Counter(records(raw))
    types, layers, cells, categories = Counter(), Counter(), Counter(), Counter()
    for (layer, name, rect, _), n in markers.items():
        types[name] += n
        layers[layer] += n
        label = NAMES.get(name,name)
        categories[label if len(label)<15 else label[:12]+".."] += n
        cells[grid_cell(rect)] += n
    n = markers.total()
    if (n != row["count"] or layers != Counter(row["layers"]) or
            categories != Counter(row["categories"])):
        if (n < row["count"] and 10000 in types.values() and
                layers <= Counter(row["layers"]) and categories <= Counter(row["categories"])):
            return dict(status="incomplete at category limit", saved=n, count=row["count"]), None
        raise ValueError("DRT log and saved markers disagree")
    busiest = sorted(cells.items(), key=lambda p:(-p[1],p[0]))[:5]
    return dict(status="matched", count=n, layers=dict(layers), categories=dict(categories),
                occupied=len(cells), peak=max(cells.values(), default=0),
                busiest=[[x,y,k] for (x,y),k in busiest],
                unchanged=None if prior is None else (prior & markers).total()), markers


def members(path):
    """Verify the original stream without extracting paths or following links."""
    prefix = dict(probe=r"\d+-project-repairrouting/tmp[a-zA-Z0-9_-]+/runs/wokwi/01-openroad-detailedrouting",
                  outer=r"\d+-openroad-detailedrouting")
    with tarfile.open(path, mode="r:gz") as f:
        files = f.getmembers()
        if any(not m.isfile() or m.size > 64*1024*1024 for m in files):
            raise ValueError("Unexpected archive member")
        if len({m.name for m in files}) != len(files) or not files or files[-1].name!="index.json":
            raise ValueError("Missing manifest or duplicate report")
        index = json.load(f.extractfile(files[-1]))
        if not isinstance(index,dict) or set(index)!={m.name for m in files[:-1]}:
            raise ValueError("Wrong report list")
        seen = set()
        for m in files[:-1]:
            stage, run, name = m.name.split("/")
            match = save_markers.NAME.fullmatch(name)
            if (not match or stage not in prefix or not re.fullmatch(r"drt-run-(0|[1-9]\d*)",run)):
                raise ValueError("Unexpected name in marker archive")
            n = int(match[2])
            item = index[m.name]
            key = (stage,int(run[8:]),n)
            if (key in seen or not re.fullmatch(prefix[stage]+"/"+re.escape(run+"/"+name), item["source"])):
                raise ValueError("Ambiguous marker source")
            seen.add(key)
            raw = f.extractfile(m).read()
            if (item["iteration"] != n or item["size"] != len(raw) or
                    item["sha256"] != sha256(raw).hexdigest()):
                raise ValueError("Marker index mismatch")
            yield key, raw


def read(path, data, stage="probe", attempt=0):
    """Use the DRT log of the selected step, including all its antenna rounds."""
    calls = iterations.read(data.decode())
    if not 0 <= attempt < len(calls):
        raise ValueError("Missing router invocation")
    rows = {row["iteration"]:row for row in calls[attempt]}
    files = {n:raw for (s,a,n),raw in members(path) if (s,a)==(stage,attempt)}
    result = []
    previous = None
    for n,raw in sorted(files.items()):
        if n not in rows:
            raise ValueError("Iteration absent from selected log")
        record, previous = compare(raw, rows[n], previous)
        result.append(dict(iteration=n, sha256=sha256(raw).hexdigest(), **record))
    return dict(stage=stage, attempt=attempt, log=sha256(data).hexdigest(),
                reports=sha256(path.read_bytes()).hexdigest(), measured=result)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("log", type=Path, help="One detailed routing step log")
    p.add_argument("--stage", choices=("probe","outer"), default="probe")
    p.add_argument("--attempt", type=int, default=0)
    a = p.parse_args()
    log = a.log.read_bytes()
    if log.startswith(b"\x1f\x8b"):
        log = gzip.decompress(log)
    print(json.dumps(read(a.archive, log, a.stage, a.attempt), indent=2))
