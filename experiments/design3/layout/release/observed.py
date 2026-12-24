# SPDX-License-Identifier: Apache-2.0
"""Bind both planner runs to the ODBs actually consumed by the two routers."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
from release.prepare import OVERLAY
from restore import digest, load, require


def bindings(out):
    sys.path.insert(0,str(HERE.parent/"guides"))
    import verify

    parent, = out.glob("*-project-repairrouting")
    probe = parent/"probe-01-openroad-detailedrouting"
    outer, = out.glob("*-openroad-detailedrouting")
    incoming = load(parent/"state_in.json")
    after = load(parent/"state_out.json")
    apply = parent/"apply/state_out.json"
    final = load(apply) if apply.is_file() else incoming
    result = {}
    for label,start,router in (("probe",incoming,probe),("final",final,outer)):
        plan = parent/("guides-"+label)
        old = load(plan/"state_in.json")
        new = load(plan/"state_out.json")
        require(old["odb"]==start["odb"] and old["odb"]!=new["odb"],"Wrong "+label+" guide input")
        require(new["odb"]==load(router/"state_in.json")["odb"],"Planner output not consumed")
        if label=="final":
            require(new["odb"]==after["odb"],"Wrong final repair state")
        before = Path(old["odb"])
        used = Path(new["odb"])
        require(used.parent.name=="guides-"+label,"Wrong guide step name")
        audit = plan/"guide-audit.json"
        check = verify.load(audit)
        verify.validate(check)
        require(check["input_odb"]==digest(before) and check["overlay"]==OVERLAY and
                check["original"]==verify.stage.ORIGINAL,"Different planner or repair input")
        cfg = load(router/"config.json")
        require(cfg["DRT_OPT_ITERS"]==60 and cfg["DRT_SEED"]==-1 and
                cfg["RT_MIN_LAYER"]=="Metal2" and cfg["RT_MAX_LAYER"]=="Metal4",
                "Changed routing bounds")
        log, = plan.glob("*.log")
        moved, = re.findall(r"Moved (\d+) short links to horizontal tracks\.",log.read_text())
        result[label] = dict(input=check["input_odb"],output=digest(used),audit=digest(audit),
                             short_links=int(moved),counts=check["counts"],sha256=check["overlay"])
    print("GUIDE INPUTS",result)
    return result
