# SPDX-License-Identifier: Apache-2.0
"""Preserve the first detailed pass while LibreLane continues antenna repair."""
from argparse import ArgumentParser
from contextlib import ExitStack
import ctypes
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import struct


SCRIPT = "e7e4e4984dff976e96fdf42561b185000bc2a9a3a21553b9bc781cfaef94447f"
PDK = "89d42ee6d2fd9b50b86a1aada6fee6673c3e6008"
HEADER = struct.Struct("iIII")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def closed(events, watch, filename):
    offset = 0
    found = False
    while offset < len(events):
        wd, mask, _, size = HEADER.unpack_from(events, offset)
        offset += HEADER.size
        require(offset + size <= len(events) and wd == watch and not mask & 0xec00,
                "Lost the first-pass directory or events")
        name = events[offset:offset+size].partition(b"\0")[0]
        offset += size
        if mask & 8 and name == filename:  # IN_CLOSE_WRITE on this file
            found = True
    return found


def wait_for_db(path):
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(os.O_CLOEXEC)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "Cannot open inotify")
    try:
        wd = libc.inotify_add_watch(fd, os.fsencode(path.parent), 0xc08)
        if wd < 0:
            raise OSError(ctypes.get_errno(), "Cannot watch first pass")
        require(not path.exists(), "Register before the first database is opened")
        while not closed(os.read(fd, 16384), wd, os.fsencode(path.name)):
            pass
    finally:
        os.close(fd)


def check_config(cfg, native, variant):
    rule = {"original":"half","ndr-none":"none"}[variant]
    common = dict(PDK="ihp-sg13cmos5l", CLOCK_PERIOD=20.833333, RT_MIN_LAYER="Metal2",
                  RT_MAX_LAYER="Metal4", GRT_OVERFLOW_ITERS=50, DRT_OPT_ITERS=60,
                  DRT_ANTENNA_REPAIR_ITERS=6)
    require(all(cfg[k] == native[k] == v for k,v in common.items()), "Different routing controls")
    require(cfg["PDK_ROOT"] == native["PDK_ROOT"] and Path(cfg["PDK_ROOT"]).name == PDK and
            cfg["DESIGN_NAME"] == native["DESIGN_NAME"], "Different process or design")
    require(cfg["CTS_APPLY_NDR"] == rule and cfg["PL_TARGET_DENSITY_PCT"] == 49 and
            cfg["RUN_IRDROP_REPORT"] is True and cfg["RUN_ANTENNA_REPAIR"] is True and
            cfg["ERROR_ON_ILLEGAL_OVERLAPS"] is False, "Different clock or flow controls")


def save(files, dest):
    result = {}
    with ExitStack() as stack:
        streams = {key:stack.enter_context(path.open("rb")) for key,path in files.items()}
        dest.mkdir()
        for key,stream in streams.items():
            size = 0
            digest = sha256()
            with (dest/(key+".gz")).open("xb") as raw:
                with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=1) as out:
                    for block in iter(lambda:stream.read(1<<20), b""):
                        size += len(block)
                        digest.update(block)
                        out.write(block)
            result[key] = dict(source=str(files[key]), bytes=size, sha256=digest.hexdigest())
    return result


def capture(project, script):
    post = project.parent
    variant = post.name.removesuffix("-post")
    require(post.name == variant+"-post" and project.name == "06-project-repairrouting",
            "Need the local extraction probe")
    dest = post.with_name(post.name+".first")
    require(sha256(script.read_bytes()).hexdigest() == SCRIPT and not dest.exists(),
            "Different router script or existing result")
    drt, = project.glob("tmp*/runs/wokwi/01-openroad-detailedrouting")
    files = dict(config=drt/"config.json", state=drt/"state_in.json",
                 resolved=post/"resolved.json", guides=project/"guides/state_out.json")
    cfg, native, state = (json.loads(files[k].read_bytes()) for k in ("resolved","config","state"))
    check_config(cfg, native, variant)
    require(state == json.loads(files["guides"].read_bytes()) and
            json.loads((project/"guides/state_in.json").read_bytes()) ==
            json.loads((project/"state_in.json").read_bytes()), "Broken repair handover")
    files["commands"] = drt/"COMMANDS"
    design = cfg["DESIGN_NAME"]
    first = drt/"drt-run-0"
    db = first/(design+".odb")
    print("Watching initial detailed pass", variant, flush=True)
    wait_for_db(db)
    files["odb"] = db
    files["drc"] = first/(design+".drc")
    result = save(files, dest)
    require(result["odb"]["bytes"] > 0, "Empty first database")
    with (dest/"capture.json").open("x") as f:
        json.dump(dict(variant=variant, drt_script=SCRIPT, files=result), f, indent=2)
    print("Captured initial pass before antenna repair", result["odb"])


if __name__ == "__main__":
    import librelane

    p = ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    capture(p.parse_args().project.resolve(), Path(librelane.__file__).parent/"scripts/openroad/drt.tcl")
