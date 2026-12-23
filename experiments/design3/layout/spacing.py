# SPDX-License-Identifier: Apache-2.0
"""Isolate clock spacing in the two local E1 placements, before routing."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re

import grt_profile
import grt_read
from restore import load, require

# dev4 OpenROAD DEF, in 1 nm units. Match the whole rule, including all
# layers. Dropping an arbitrary NONDEFAULTRULES block might hide differences.
RULE = """    - CTS_NDR_{}
      + LAYER Metal1 WIDTH 160 SPACING 360
      + LAYER Metal2 WIDTH 200 SPACING 420
      + LAYER Metal3 WIDTH 200 SPACING 420
      + LAYER Metal4 WIDTH 200 SPACING 420
      + LAYER TopMetal1 WIDTH 1640 SPACING 3280
    ;
"""
CLOCK = re.compile(rb" \+ USE CLOCK(?: \+ NONDEFAULTRULE CTS_NDR_(\d+))? $")
ASSIGN = re.compile(rb" \+ NONDEFAULTRULE CTS_NDR_\d+(?= ;)")


def isolate(ordinary, half):
    require(ordinary.count(b"\nUNITS DISTANCE MICRONS 1000 ;\n")==1, "Unexpected DEF units")
    require(b"NONDEFAULTRULE" not in ordinary, "Rule in the ordinary DEF")
    headers = re.findall(rb"^NONDEFAULTRULES (\d+) ;$", half, re.M)
    require(len(headers)==1 and 0<int(headers[0])<1000, "Expected one set of clock rules")
    n = int(headers[0])
    rules = (f"NONDEFAULTRULES {n} ;\n"+"".join(RULE.format(i) for i in range(n))
             +"END NONDEFAULTRULES\n").encode()
    require(half.count(rules)==1, "Unknown rule definition")
    body = half.replace(rules,b"")
    nets = re.findall(rb"^NETS (\d+) ;\n(.*?)^END NETS$",body,re.M|re.S)
    require(len(nets)==1, "Expected one NETS section")
    rows = nets[0][1].split(b";")
    require(len(rows)==1+int(nets[0][0]) and not rows[-1].strip(), "Wrong net count")
    clocks = set()
    assigned = {}
    for row in rows[:-1]:
        clock = CLOCK.search(row)
        if clock:
            name = row.split(None,2)[1].decode()
            require(name not in clocks,"Repeated clock net")
            clocks.add(name)
            if clock[1] is not None:
                assigned[name] = int(clock[1])
    require(set(assigned.values())==set(range(n)),"Unused or unknown clock spacing rule")
    clean,changes = ASSIGN.subn(b"",body)
    require(changes==len(assigned)==body.count(b"NONDEFAULTRULE"), "Unexpected rule assignment")
    require(clean==ordinary, "DEF differs outside clock spacing")
    return dict(clock_nets=len(clocks),definitions=n,assignments=len(assigned),rule_by_net=assigned)


def compare(work):
    root = work/"chip/runs"
    base = load(root/"base/resolved.json")
    require(grt_profile.identify(base,resolved=True)=="original" and base["PL_TARGET_DENSITY_PCT"]==49,
            "Expected the default 49% placement")
    placement = grt_read.step(root/"base","detailedplacement")/"state_out.json"
    boundaries = {}
    for label in ("ndr-none","iters5","iters10","original"):
        run = root/label
        cfg = load(run/"resolved.json")
        require(cfg==base|grt_profile.OPTIONS[label],"Other setting changed")
        entry = grt_read.step(run,"globalrouting")/"state_in.json"
        if label in ("original","iters10"):
            grt_read.handover(boundaries["iters5"][1],entry)
            continue
        cts = grt_read.step(run,"cts")
        grt_read.handover(placement,cts/"state_in.json")
        grt_read.clock_rule(cts,cfg["CTS_APPLY_NDR"])
        boundaries[label] = cts/"state_out.json",entry

    record = {}
    for index,step in enumerate(("after_cts","before_route")):
        a,b = (load(pair[index]) for pair in boundaries.values())
        files = {}
        for field in ("nl","sdc","def"):
            left,right = (Path(state[field]).read_bytes() for state in (a,b))
            if field=="def":
                diff = isolate(left,right)
                if index:
                    require(record["spacing"]==diff,"Clock assignments changed during repair")
                record["spacing"] = diff
                files["half_def"] = sha256(right).hexdigest()
            else:
                require(left==right,"Different "+field)
            files[field] = sha256(left).hexdigest()
        record[step] = dict(instances=a["metrics"]["design__instance__count"],sha256=files)
    return record


def check_route(data,initial,soft):
    """Compare FastRoute cost changes with actual database assignments."""
    changes=set(soft)
    require(changes<=initial.keys() and len(changes)==len(soft),"Unknown or repeated soft NDR")
    found = re.findall(rb"^NETS (\d+) ;\n(.*?)^END NETS$",data,re.M|re.S)
    require(len(found)==1,"No unique NETS section")
    count,raw = found[0]
    rows = raw.split(b";")
    require(len(rows)==int(count)+1 and not rows[-1].strip(),"Wrong net count")
    saved = {}
    names = set()
    for row in rows[:-1]:
        if b" + USE CLOCK" in row:
            name = row.split(None,2)[1].decode()
            require(name not in names,"Repeated clock")
            names.add(name)
            rule = re.search(rb" \+ USE CLOCK \+ NONDEFAULTRULE CTS_NDR_(\d+)\s",row)
            if rule:
                saved[name]=int(rule[1])
    require(initial.keys()<=names,"Missing clock")
    require(len(saved)==raw.count(b"NONDEFAULTRULE") and saved.items()<=initial.items(),
            "Unexpected clock rule")
    return dict(assigned_before=len(initial),softened_in_router=len(changes),
                assigned_after=len(saved),softened_still_assigned=len(changes & saved.keys()),
                missing_after=sorted(initial.keys()-saved.keys()),def_sha256=sha256(data).hexdigest())


def report(work,profile):
    row = grt_read.local(work,[profile])["trials"][profile]
    root = work/"chip/runs"/profile
    step = grt_read.step(root,"globalrouting")
    initial = compare(work)["spacing"]["rule_by_net"] if profile!="ndr-none" else {}
    def_file = Path(load(step/"state_out.json")["def"])
    return check_route(def_file.read_bytes(),initial,row["relaxed"])


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("--route",choices=("original","ndr-none","iters5","iters10"))
    a=p.parse_args()
    print(json.dumps(report(a.work,a.route) if a.route else compare(a.work),indent=2))
