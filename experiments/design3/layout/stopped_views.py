# SPDX-License-Identifier: Apache-2.0
"""Preserve the exact inputs to extracted timing when a later physical step fails."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path
import shutil

import macro_feedback
from restore import digest, load, require


def keep(work):
    work = work.resolve()
    run = work/"chip/runs/wokwi"
    evidence = work/"evidence"
    dest = work/"stopped"
    require(not dest.exists(), "Will not replace a diagnostic")
    sta, = run.glob("*-openroad-stapostpnr")
    rcx, = run.glob("*-openroad-rcx")
    before = load(sta/"state_in.json")
    after = load(sta/"state_out.json")
    require(before == load(rcx/"state_out.json"), "Timing did not follow extraction")
    sums = load(evidence/"timed-hashes.json")
    files = {}
    for k in ("def","odb","sdc","nl","spef"):
        require(before[k] == after[k], "Changed timing input "+k)
        value = before[k]
        if k == "spef":
            require(list(value)==["nom_*"], "Missing nominal parasitics")
            value = value["nom_*"]
        path = Path(value)
        require(path.resolve(strict=True).is_relative_to(run) and path.suffix=="."+("v" if k=="nl" else k)
                and path.is_file() and path.stat().st_size>0, "Unexpected view "+k)
        if k != "spef":
            require(digest(path)==sums[k],"Different timing hash "+k)
        files[k] = path

    dest.mkdir()
    record = dict(scope="Failed job, diagnostic only", sha256={}, sta=digest(sta/"state_out.json"))
    for k,path in files.items():
        target=dest/path.name
        require(not target.exists(),"Duplicate view")
        shutil.copyfile(path,target)
        record["sha256"][k]=digest(target)
        require(digest(path)==record["sha256"][k], "Changed while saving "+k)

    feedback = list(run.glob("*-magic-spiceextraction/feedback.txt"))
    if feedback:
        report, = feedback
        extraction = report.parent
        require(load(extraction/"state_in.json")["def"]==after["def"] and
                Decimal((extraction/"cif_scale.txt").read_text().strip())==Decimal("0.005"),
                "Magic used a different DEF or scale")
        shutil.copyfile(report,dest/"feedback.txt")
        n=load(extraction/"state_out.json")["metrics"][macro_feedback.METRIC]
        record["overlaps"]=macro_feedback.inspect(work/"chip/verif/layout",dest/files["def"].name,
                                                   dest/"feedback.txt",n)
    with (dest/"diagnostic.json").open("x") as f:
        json.dump(record,f,indent=2)
    return record


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    print(keep(p.parse_args().work))
