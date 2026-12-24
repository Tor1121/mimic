# SPDX-License-Identifier: Apache-2.0
"""Save one local probe's raw timing reports before its temporary tree closes."""
from argparse import ArgumentParser
import ctypes
import os
from pathlib import Path


def wait_snapshot(root):
    # save_snapshot creates "final" after the last state_out.json is written.
    # Block on directory changes in this run only. Exit if the probe fails.
    libc=ctypes.CDLL(None,use_errno=True)
    fd=libc.inotify_init1(os.O_CLOEXEC)
    if fd<0:
        raise OSError(ctypes.get_errno(),"Cannot open inotify")
    try:
        # IN_MOVED_TO, IN_CREATE, IN_DELETE_SELF
        if libc.inotify_add_watch(fd,os.fsencode(root),0x80|0x100|0x400)<0:
            raise OSError(ctypes.get_errno(),"Cannot observe local probe")
        while not (root/"final").exists():
            if not root.is_dir():
                raise FileNotFoundError("Probe ended without a snapshot")
            os.read(fd,16384)
    finally:
        os.close(fd)


def capture(project):
    root,=project.glob("tmp*/runs/wokwi")
    post=project.parent
    dest=post.with_name(post.name+".probe")
    if project.name.split("-",1)[-1]!="project-repairrouting" or dest.exists():
        raise ValueError("Need one live probe with an unused sibling output")
    wait_snapshot(root)
    steps=sorted(p for p in root.glob("[0-9]*-*") if p.is_dir())
    if len(steps)!=9 or steps[-1].name!="09-openroad-stapostpnr":
        raise ValueError("Unexpected probe sequence")
    paths=[s/("state_"+key+".json") for s in steps for key in ("in","out")]
    for report in ("skew.min.rpt","skew.max.rpt","ws.min.rpt","ws.max.rpt"):
        corners=sorted(steps[-1].glob("nom_*/"+report))
        if len(corners)!=3:
            raise ValueError("Missing records for "+report)
        paths.extend(corners)
    data={p.relative_to(root):p.read_bytes() for p in paths}
    dest.mkdir()
    for name,content in data.items():
        path=dest/name
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as out:
            out.write(content)
    print("Preserved",len(data),"files from the provisional route in",dest)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path,help="Live NN-project-repairrouting directory")
    capture(p.parse_args().project.resolve())
