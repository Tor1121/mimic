# SPDX-License-Identifier: Apache-2.0
"""Retain all views read by CTS, before the choice of clock spacing can matter."""
from argparse import ArgumentParser
from pathlib import Path
import shutil

import dev4
import grt_profile
from grt_read import handover, step
from reproduce_sta import CORNERS
from restore import digest, load, one, require

VIEWS = {"json_h":".h.json", "vh":".vh", "nl":".nl.v", "pnl":".pnl.v",
         "odb":".odb", "sdc":".sdc", "def":".def"}


def files(state, root, design):
    """The other run's paths are never used as destinations or opened on readback."""
    require(set(state)==set(VIEWS)|{"sdf","metrics"} and set(state["sdf"])==set(CORNERS),
            "Missing or unexpected CTS input")
    entries = {key:(Path(state[key]),design+ext) for key,ext in VIEWS.items()}
    entries.update({corner:(Path(state["sdf"][corner]),design+"__"+corner+".sdf")
                    for corner in CORNERS})
    for path,name in entries.values():
        require(path.is_absolute() and path.is_relative_to(root) and ".." not in path.parts
                and path.name==name and Path(name).name==name, "Unexpected input path")
    return {key:path for key,(path,_) in entries.items()}


def describe(evidence):
    cfg = load(evidence/"resolved.json")
    raw = load(evidence/"config_merged.json")
    dev4.validate(raw,classify=True)
    dev4.validate(cfg,resolved=True,classify=True)
    profile = grt_profile.identify(raw)
    require(profile==grt_profile.identify(cfg,resolved=True),"Clock setting changed")
    require(cfg["PL_TARGET_DENSITY_PCT"]==raw["PL_TARGET_DENSITY_PCT"]==49,"Expected 49 percent")
    e1 = load(dev4.HERE.parent/"identity.json")["variants"]["e1"]
    require((evidence/"variant.txt").read_text().strip()=="e1" and
            [s.split()[-1] for s in (evidence/"stage.txt").read_text().splitlines()][-2:]
            == [e1["tree"],e1["src"]],"Expected frozen E1")
    require(load(evidence/"toolchain.json")==dev4.identify(),"Different toolchain")
    before = step(evidence,"detailedplacement")/"state_out.json"
    after = step(evidence,"cts")/"state_in.json"
    handover(before, after)
    current = load(after)
    root = Path(current["odb"]).parent.parent
    require(root.name=="wokwi" and Path(current["odb"]).parent.name==before.parent.name,
            "Wrong placement database")
    inputs = files(current,root,cfg["DESIGN_NAME"])
    return inputs, dict(variant="e1", source=e1["src"], profile=profile,
                        state_sha256=digest(after),flow_sha256=digest(evidence/"flow-inputs.json"),
                        resolved_sha256=digest(evidence/"resolved.json"))


def verify(evidence, saved):
    inputs, receipt = describe(evidence)
    paths = {k:saved/v.name for k,v in inputs.items()}
    require({p.name for p in saved.iterdir()}=={p.name for p in paths.values()}|{"manifest.json"},
            "Changed view list")
    require(all(p.is_file() and not p.is_symlink() and p.stat().st_size for p in paths.values()),
            "Missing or linked file")
    hashes = {k:digest(p) for k,p in paths.items()}
    require({k:hashes[k] for k in ("odb","nl","sdc")}==load(evidence/"router-inputs.json")["cts"],
            "Different CTS input")
    receipt.update(views=hashes)
    require(load(saved/"manifest.json")==receipt,"Different placement files")
    return receipt


def save(work, saved):
    root = (work/"chip/runs/wokwi").resolve(strict=True)
    inputs, receipt = describe(work/"evidence")
    saved.mkdir()
    hashes = {}
    for k,p in inputs.items():
        require(p.resolve(strict=True)==p and p.is_relative_to(root) and p.is_file(),
                "Input outside this run")
        hashes[k] = digest(p)
        shutil.copyfile(p,saved/p.name)
    dev4.dump(saved/"manifest.json",receipt|dict(views=hashes))
    return verify(work/"evidence",saved)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path,help="The original work directory or unpacked report archive")
    p.add_argument("saved",type=Path)
    p.add_argument("--verify",action="store_true")
    a = p.parse_args()
    result = verify(one(a.work,"stage.txt").parent,a.saved) if a.verify else save(a.work,a.saved)
    print(result["profile"],result["state_sha256"],len(result["views"]),"verified views")
