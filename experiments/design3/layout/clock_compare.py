# SPDX-License-Identifier: Apache-2.0
"""E1 clock spacing, after detailed route and RC extraction. No pass certification."""
from argparse import ArgumentParser
import json
import math
from pathlib import Path
import re

import dev4
import grt_profile
from grt_read import step, match
from reproduce_sta import CORNERS
from restore import digest, load, one, require

NUM = r"([+-]?\d+(?:\.\d+)?(?:[eE][+\-]?\d+)?)"
FIELDS = ("setup_ns", "hold_ns", "setup_skew_ns", "hold_skew_ns")


def corner_metrics(values):
    """Keep signs and use only the measurements qualified by process corner."""
    rows = {c:{} for c in CORNERS}
    for arc in ("setup","hold"):
        for field,prefix in ((arc+"_ns",f"timing__{arc}__ws__corner:"),
                             (arc+"_skew_ns",f"clock__skew__worst_{arc}__corner:")):
            require({k.removeprefix(prefix) for k in values if k.startswith(prefix)}==set(CORNERS),
                    "Incomplete or unexpected corners for "+field)
            for c in CORNERS:
                value = values[prefix+c]
                require(type(value) in (int,float) and math.isfinite(value), "Nonfinite timing")
                rows[c][field] = value
    return rows


def limiting(corners):
    """Use the three named corners. The unqualified skew entry can be less severe."""
    require(set(corners)==set(CORNERS), "Incomplete set of clock corners")
    rows = {}
    for field in FIELDS:
        values = [corners[c][field] for c in CORNERS]
        require(all(type(x) in (int, float) and math.isfinite(x) for x in values),
                "Invalid clock measurement")
        # A larger source-minus-target skew hurts setup. The opposite hurts hold.
        worst = max(values) if field=="setup_skew_ns" else min(values)
        rows[field] = dict(value=worst, corners=[c for c in CORNERS if corners[c][field]==worst])
    return rows


def clock_pins(report):
    """Save the reported pin and transition. A different pair can become worst."""
    pair = {}
    for end in ("source", "target"):
        pins = re.findall(r"^[ \t]*"+NUM+r"[ \t]+"+end+r" latency[ \t]+(\S+)"
                          r"(?:[ \t]+([\^v]))?[ \t]*$",report,re.M)
        require(len(pins)==1, "Missing or ambiguous clock "+end)
        _, name, edge = pins[0]
        pair[end] = dict(pin=name,edge=edge or None)
    return pair


def parse_skew(text, corner, arc):
    """Retain the sign, including the clock uncertainty and CRPR terms."""
    require(f"Clock Skew ({arc.title()})" in text and f"{corner} Corner" in text,
            "Wrong skew report")
    require(re.findall(r"^Clock (\S+)\s*$",text,re.M)==["clk"], "Different clock")
    row = {}
    for name, suffix in (("source","source latency"),("target","target latency"),
                         ("uncertainty","clock uncertainty"),("crpr","CRPR"),("skew",arc+" skew")):
        row[name] = float(match(r"^\s*"+NUM+" "+suffix+r"(?: .*)?$",text,suffix))
    require(all(math.isfinite(v) for v in row.values()), "Nonfinite skew")
    # OpenSTA prints the target term already negated.
    row["latency_difference"] = row["source"]+row["target"]
    require(abs(row["latency_difference"]+row["uncertainty"]+row["crpr"]-row["skew"])<0.000003,
            "Skew does not add up")
    return row


def timing_reports(path, *, old=False):
    """Read the RCX-to-STA handover before checking the route's own marker source."""
    sta = step(path,"stapostpnr")
    entering = load(sta/"state_in.json")
    timed = load(sta/"state_out.json")
    require(load(step(path,"rcx")/"state_out.json")==entering, "Different extraction input")
    require(list(entering["spef"])==["nom_*"] and entering["spef"]["nom_*"].endswith(".spef"),
            "No nominal extraction")
    for k in ("nl","sdc","odb","def","spef"):
        require(entering[k] and entering[k]==timed[k], "STA input mismatch for "+k)
    terms, pins = {}, {}
    values = timed["metrics"]
    result = corner_metrics(values)
    for corner in CORNERS:
        row = result[corner]
        terms[corner] = {}
        pins[corner] = {}
        for arc, mode in (("setup","max"),("hold","min")):
            slack = row[arc+"_ns"]
            skew = row[arc+"_skew_ns"]
            root = sta/corner
            ws = (root/("ws."+mode+".rpt")).read_text()
            require(f"Worst Slack ({arc.title()})" in ws and
                    float(match("^"+corner+": "+NUM+r"\s*$",ws,"slack"))==slack, "Slack differs")
            report = root/("skew."+mode+".rpt")
            if not old or report.exists():
                raw = report.read_text()
                parts = parse_skew(raw,corner,arc)
                require(abs(skew-parts["skew"])<=0.00000051, "Clock skew differs")
                terms[corner][arc] = parts
                pins[corner][arc] = clock_pins(raw)
    row = dict(corners=result, terms_ns=terms, skew_pins=pins, limiting=limiting(result),
               sta_sha256=digest(sta/"state_out.json"),
               setup_ns=min(x["setup_ns"] for x in result.values()),
               hold_ns=min(x["hold_ns"] for x in result.values()))
    return row, entering["metrics"], values


def read_sta(path, *, old=False):
    row, entering, values = timing_reports(path,old=old)
    require(values["route__drc_errors"]==entering["route__drc_errors"],
            "Different routing count")
    return dict(row,drc=values["route__drc_errors"])


def read(path):
    base = one(path,"stage.txt").parent
    tools = dev4.identify()
    require(load(base/"toolchain.json")==tools and (base/"image.txt").read_text().strip()==tools["image"],
            "Different toolchain")
    e1 = load(dev4.HERE.parent/"identity.json")["variants"]["e1"]
    require((base/"variant.txt").read_text().strip()=="e1" and
            [x.split()[-1] for x in (base/"stage.txt").read_text().splitlines()][-2:]==[e1["tree"],e1["src"]],
            "Expected frozen E1")
    raw, cfg = [load(base/f) for f in ("config_merged.json","resolved.json")]
    dev4.validate(raw,classify=True)
    dev4.validate(cfg,resolved=True,classify=True)
    name = grt_profile.identify(raw)
    require(grt_profile.identify(cfg,resolved=True)==name, "Different router selection")
    require(raw["PL_TARGET_DENSITY_PCT"]==cfg["PL_TARGET_DENSITY_PCT"]==49, "Expected 49 percent")
    marker = base/"router-inputs.json"
    old = name=="original" and not marker.exists()
    placement = None if old else load(marker)["cts"]
    if not old:
        require(set(placement)=={"odb","sdc","nl"} and
                all(re.fullmatch(r"[0-9a-f]{64}",s) for s in placement.values()), "Missing CTS hashes")
    routed = step(base,"detailedrouting")
    require((routed/"state_out.json").is_file() and (routed/"runtime.txt").is_file(),
            "Detailed routing incomplete")
    metrics = read_sta(base,old=old)
    measured = load(base/"timed-hashes.json")
    require(all(re.fullmatch(r"[0-9a-f]{64}",measured[k]) for k in ("sdc","odb","def","nl")),
            "Missing post-route inputs")
    return dict(profile=name,src=e1["src"],requested=49,version=tools["version"],pdk=tools["pdk"],
                clock_ns=cfg["CLOCK_PERIOD"],placed_sha256=placement,views_sha256=measured,
                merged=raw,flow_inputs=load(base/"flow-inputs.json"),resolved=cfg,**metrics)


def compare(before,after):
    require(before["profile"]=="original" and after["profile"]=="ndr-none","Expected half then none")
    require(("probe_sha256" in before)==("probe_sha256" in after),"Different stages of detailed routing")
    require(("first_sha256" in before)==("first_sha256" in after),"Different antenna repair stages")
    for k in ("version","pdk","src","requested","clock_ns","flow_inputs"):
        require(before[k]==after[k],"Different "+k)
    require(before["merged"]|{"CTS_APPLY_NDR":"none"}==after["merged"],"Different merged inputs")
    require(before["resolved"]|{"CTS_APPLY_NDR":"none"}==after["resolved"],"Different resolved inputs")
    if before["placed_sha256"] is not None:
        require(before["placed_sha256"]==after["placed_sha256"],"Different placement")
    delta = {c:{k:after["corners"][c][k]-before["corners"][c][k] for k in FIELDS} for c in CORNERS}
    lo,hi = (limiting(row["corners"]) for row in (before,after))
    extrema = {k:hi[k]["value"]-lo[k]["value"] for k in FIELDS}
    def same(c,arc):
        a,b = (r["skew_pins"][c].get(arc) for r in (before,after))
        return a==b if a and b else None
    return dict(placement_hashes_compared=before["placed_sha256"] is not None,
                worst_none_minus_half_ns=extrema,
                same_reported_clock_pins={c:{a:same(c,a) for a in ("setup","hold")} for c in CORNERS},
                none_minus_half_ns=delta, setup_delta_ns=after["setup_ns"]-before["setup_ns"],
                hold_delta_ns=after["hold_ns"]-before["hold_ns"])


def public(row):
    return {k:v for k,v in row.items() if k not in ("merged","resolved","flow_inputs")}


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("reports",type=Path,help="Unpacked evidence for the normal-spacing run")
    p.add_argument("--default",type=Path,help="Unpacked evidence for the default reference")
    a = p.parse_args()
    selected = read(a.reports)
    out = dict(scope="Post-route comparison only",trial=public(selected))
    if a.default:
        reference = read(a.default)
        out.update(reference=public(reference),comparison=compare(reference,selected))
    print(json.dumps(out,indent=2,allow_nan=False))
