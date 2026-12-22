# SPDX-License-Identifier: Apache-2.0
"""Compare unmodified route reports. The only source change allowed is the fair arbiter."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
TAG="773f7fb7de14f41ede6586c1e976e08766734a80"
PIN={47:"771218f8ecf784e3391221626ad46b5cc39d47848e40056ad6ad5737221b6fb7",
     48:"7eee35dd0c07c686236717bb9dd63ad5e935800e1bebc53cd8d6ffa6d5e88e77"}
CORNERS=("nom_slow_1p08V_125C","nom_typ_1p20V_25C","nom_fast_1p32V_m40C")
FIELDS=("setup_ns","hold_ns","cells","area_um2","wire_um","VPWR_mV","VGND_mV")
BAD=("drc","antenna","antenna_pins","open","grid","setup_fail","hold_fail","slew","fanout","cap",
     "design__lvs_error__count","magic__illegal_overlap__count")


def require(condition,why):
    if not condition:
        raise ValueError(why)


def references(request):
    require(request in PIN,"No pinned reference")
    doc=json.loads((ROOT/"identity.json").read_bytes())
    require(doc["variants"]["fair"]["patches"]==["fair/order.patch"] and
            sha256((HERE/"order.patch").read_bytes()).hexdigest()==doc["layers"]["fair/order.patch"],
            "Different experiment")
    raw=subprocess.check_output(["git","show",f"{TAG}:experiments/design2/results/routed-{request}.json"],
                                cwd=ROOT)
    require(sha256(raw).hexdigest()==PIN[request],"Corrupt reference")
    ref=json.loads(raw)
    # The tagged measurements used an older checkout than the final
    # software replay. Pin both records and require the same RTL tree.
    folder=TAG+":experiments/design2/"
    saved=json.loads(subprocess.check_output(["git","show",folder+"combined/near-pins.json"],cwd=ROOT))
    pinned=json.loads(subprocess.check_output(["git","show",folder+"candidate_a/identity.json"],cwd=ROOT))
    require(pinned["tree"]==doc["parent"] and ref["staged_tree"]==saved["staged_tree"]
            and ref["src"]==saved["source"]==pinned["src"]==doc["parent_src"]
            and ref["librelane_status"]==0 and ref["scope"]=="gds" and "selection" not in ref,
            "Reference is not the ordinary candidate")
    return doc["variants"]["fair"],ref


def measure(info,corners):
    require(all(type(info[k]) in (float,int) and math.isfinite(info[k]) for k in FIELDS),
            "Missing measurement")
    require(all(info[k]==0 for k in BAD) and info["disconnected"]==1 and
            info["VPWR_connected"] and info["VGND_connected"],"Review failed route separately")
    result={k:info[k] for k in FIELDS}
    result["corners"]={}
    for c in CORNERS:
        record=corners[c]
        require(all(record[m]==0 for m in ("unexplained","setup","hold","slew","cap","fanout")),
                "Review violations separately")
        result["corners"][c]={t:record[t] for t in ("setup_ns","hold_ns")}
    for k in ("setup_ns","hold_ns"):
        values=[result["corners"][c][k] for c in CORNERS]
        require(all(math.isfinite(v) for v in values) and result[k]==min(values),"Different minimum")
    return result


def difference(ordinary,trial):
    change={k:trial[k]-ordinary[k] for k in FIELDS}
    change["area_percent"]=100*change["area_um2"]/ordinary["area_um2"]
    change["corners"]={c:{k:trial["corners"][c][k]-ordinary["corners"][c][k]
                         for k in ("setup_ns","hold_ns")} for c in CORNERS}
    return change


def compare(path):
    facts=json.loads(path.read_bytes())
    request=facts["requested"]
    stage,ref=references(request)
    require(facts["variant"]=="fair" and facts["source"]==stage["src"] and
            facts["staged_tree"]==stage["tree"] and facts["clock_ns"]==20.833333,"Wrong source or clock")
    require(facts["phase"]=="post-route" and facts["tool_exit"]==0 and
            not any(facts["reported_checks"].values()),"Not a completed run")
    require(facts["archive"]["name"]==f"d3-fair-{request}-reports","Wrong layout method")
    points=facts["metrics"]
    require(points["request"]==ref["request"]==request and points["initial"]==ref["initial"] and
            points["macro_um2"]==ref["macro_um2"] and points["nl_sha256"]!=ref["nl_sha256"],
            "Not a matched pair")
    require(points["nl_sha256"]==facts["reported_views"]["nl"] and
            points["def_sha256"]==facts["reported_views"]["def"],"Wrong measured views")
    ordinary=measure(ref,ref["corners"])
    trial=measure(points,facts["corners"])
    return dict(request=request,initial=points["initial"],reference_commit=TAG,reference_sha256=PIN[request],
                report_sha256=sha256(path.read_bytes()).hexdigest(),archive=facts["archive"],
                ordinary_netlist=ref["nl_sha256"],fair_netlist=points["nl_sha256"],
                candidate_A=ordinary,fair=trial,change=difference(ordinary,trial))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("reports",type=Path,nargs="+")
    opts=p.parse_args()
    pairs=sorted((compare(path) for path in opts.reports),key=lambda r:r["initial"])
    require(len({p["initial"] for p in pairs})==len(pairs),"Repeated placement")
    print(json.dumps(pairs,indent=2))
