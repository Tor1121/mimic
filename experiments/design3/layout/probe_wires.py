# SPDX-License-Identifier: Apache-2.0
"""Read a temporary routing probe's own DEF, SPEF and critical paths before cleanup."""
from argparse import ArgumentParser
from contextlib import ExitStack
import gzip
from hashlib import sha256
import json
from pathlib import Path

from probe_reports import wait_snapshot
from reproduce_sta import CORNERS, require, load

STA = "09-openroad-stapostpnr"
RCX = "08-openroad-rcx"
PATHS = [f"{corner}/{kind}.rpt" for corner in CORNERS for kind in ("max","min")]


def sources(sta):
    require(set(sta["spef"])=={"nom_*"},"Need the nominal extraction")
    return {"placed.def":Path(sta["def"]),"extracted.spef":Path(sta["spef"]["nom_*"])}


def capture(project):
    project=project.resolve()
    root,=project.glob("tmp*/runs/wokwi")
    post=project.parent
    dest=post.with_name(post.name+".wires")
    require(project.name.endswith("-project-repairrouting") and not dest.exists(),
            "Need a new local probe")
    wait_snapshot(root)
    state=(root/STA/"state_in.json").read_bytes()
    sta=json.loads(state)
    require(sta==load(root/RCX/"state_out.json"),"Different RCX and STA inputs")
    files=sources(sta)
    files.update({k:root/STA/k for k in PATHS})
    hashes={}
    # Opening all inputs first lets the flow remove its scratch tree immediately.
    with ExitStack() as stack:
        streams={}
        for key,path in files.items():
            require(path.resolve().is_relative_to(root),"Input outside this probe")
            streams[key]=stack.enter_context(path.open("rb"))
        dest.mkdir()
        for key,stream in streams.items():
            out=dest/(key+".gz")
            out.parent.mkdir(exist_ok=True)
            h=sha256()
            with out.open("xb") as f, gzip.GzipFile(fileobj=f,mode="wb",compresslevel=1,mtime=0) as z:
                for block in iter(lambda:stream.read(1024*1024),b""):
                    h.update(block)
                    z.write(block)
            hashes[key]=h.hexdigest()
    result=dict(sta_in=sha256(state).hexdigest(),raw=hashes)
    with (dest/"inputs.json").open("x") as f:
        print(json.dumps(result,indent=2),file=f)
    return dest


def review(project):
    # Require the separate timing capture to match before following any paths.
    import clock_local
    import connections
    post=project.parent
    probe=post.with_name(post.name+".probe")
    dest=post.with_name(post.name+".wires")
    manifest=load(dest/"inputs.json")
    state=(probe/STA/"state_in.json").read_bytes()
    require(sha256(state).hexdigest()==manifest["sta_in"],"Different timing probe")
    require(json.loads(state)==load(probe/RCX/"state_out.json"),"Different extraction")
    checked=clock_local.with_reports(project)
    require(set(manifest["raw"])==set(PATHS)|{"placed.def","extracted.spef"},"Incomplete probe")
    for name,expected in manifest["raw"].items():
        h=sha256()
        with gzip.open(dest/(name+".gz")) as f:
            for block in iter(lambda:f.read(1024*1024),b""):
                h.update(block)
        require(h.hexdigest()==expected,"Changed "+name)
    log,=post.glob("*-openroad-resizertimingpostgrt/openroad-resizertimingpostgrt.log")
    nets=connections.wires(dest/"placed.def.gz")
    alerts=connections.warnings(log.read_text(),nets)
    counts=connections.extracted(dest/"extracted.spef.gz",nets)
    return dict(scope="First detailed route only, before final repairs and checks",
                probe_sha256=checked["probe_sha256"],sta_in=manifest["sta_in"],
                def_sha256=manifest["raw"]["placed.def"],spef_sha256=manifest["raw"]["extracted.spef"],
                log_sha256=connections.digest(log),drc=checked["drc"],unused_port="ena",**counts,**alerts)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("project",type=Path)
    parser.add_argument("--read",action="store_true",help="Verify a completed capture")
    args=parser.parse_args()
    if args.read:
        print(json.dumps(review(args.project.resolve()),indent=2))
    else:
        print(capture(args.project))
