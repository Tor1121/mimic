# SPDX-License-Identifier: Apache-2.0
"""What did the delay cells buy? Use only the inputs and STA of the same repair."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import hold_paths as hp
from restore import IMAGE, LEGACY, corners, digest, load, require, toolchain
from reserve import choose, verify

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "verif/layout"))
from electrical import cells  # noqa: E402

FIELDS = dict(cells="design__instance__count__stdcell", area_um2="design__instance__area__stdcell",
              wire_um="route__wirelength", setup_ns="timing__setup__ws", hold_ns="timing__hold__ws")


def endpoint(values, selected):
    pin = min(values, key=lambda k: (values[k][0], k))
    return dict(pin=pin, cell=values[pin][1], slack_ns=values[pin][0], inserted=selected.get(pin))


def changes(before, after, selected):
    """Compare the same corner, path type and sink in each pair."""
    matched = set(before) & set(after)
    require(all(before[p][1] == after[p][1] for p in matched), "Changed endpoint type")
    groups = {}
    for code in sorted(set(selected.values()) | {"unchanged"}):
        names = {p for p, k in selected.items() if k == code}
        if code == "unchanged":
            names = (set(before) | set(after)) - set(selected)
        both = names & matched
        deltas = sorted(round(after[p][0]-before[p][0], 6) for p in both)
        groups[code] = dict(before=len(names & set(before)), after=len(names & set(after)),
                            paired=len(deltas), improved=sum(x > 0 for x in deltas),
                            decreased=sum(x < 0 for x in deltas),
                            min_delta_ns=min(deltas, default=None), max_delta_ns=max(deltas, default=None))
    return dict(before=endpoint(before, selected), after=endpoint(after, selected), groups=groups)


def compare_views(chip, run, route, sta, selected):
    """Compare the actual post-route inputs to STA, even before a final view exists."""
    hashes = {}
    def pair(kind):
        a, = (chip / "inputs" / kind).iterdir()
        # Resolve only the step's own files, relative to the supplied run.
        path = Path(sta[kind])
        b = run / path.parent.name / path.name
        require(b.is_file() and b.parent.parent == run and not b.parent.name.startswith("."),
                "Missing timing input")
        require(digest(a) == route["reported_views"][kind], "Different original "+kind)
        hashes[kind] = digest(b)
        return a.read_text(), b.read_text()
    placed, added = verify.check_placement(*pair("def"))
    connected, delays = verify.check_pins(*(cells(x) for x in pair("nl")), selected)
    require(placed == connected and added == delays, "DEF and netlist disagree")
    return dict(before=placed, cells=dict(sorted(added.items())), after_sha256=hashes)


def analyze(route, paths, verified, work):
    chip, evidence = work / "chip", work / "evidence"
    run = chip / "runs/wokwi"
    version = toolchain(route)
    config = load(run / "resolved.json")
    require(config["meta"]["librelane_version"] == version and
            config["PL_TARGET_DENSITY_PCT"] == route["requested"] and
            config["CLOCK_PERIOD"] == route["clock_ns"] == 20.833333, "Different layout")
    if version == LEGACY:
        image = IMAGE
    else:
        require(load(evidence / "toolchain.json") == route["toolchain"], "Different toolchain")
        image = route["toolchain"]["image"]
    require((evidence / "image.txt").read_text().strip() == image, "Different image")
    require(route["phase"] == "post-route" and route["tool_exit"] == 0 and
            route["variant"] == (evidence / "variant.txt").read_text().strip(), "Wrong source")
    stage = [x.split()[-1] for x in (evidence / "stage.txt").read_text().splitlines()]
    require(stage[-2:] == [route["staged_tree"], route["source"]], "Different circuit")
    require(all(verified[k] == route[k] for k in
                ("variant", "source", "staged_tree", "requested", "clock_ns")) and
            verified["initial"] == route["metrics"]["initial"] and
            verified["librelane_status"] == 0, "Different restored route")
    selection = load(evidence / "selection.json")
    require(set(selection["inputs_sha256"]) == {"def","nl","odb","sdc","pnl","json_h","vh"},
            "Incomplete inputs")
    for view, stamp in selection["inputs_sha256"].items():
        source, = (chip / "inputs" / view).iterdir()
        # The powered netlist and two headers are bound during verified
        # database restoration. The original view list has only four of the seven.
        require(digest(source) == stamp == verified["verified_sha256"][view], "Changed input "+view)
        if view in route["reported_views"]:
            require(stamp == route["reported_views"][view], "Unrelated source view "+view)
    original, = paths.rglob("*-openroad-stapostpnr")
    repair, = run.glob("*-openroad-stapostpnr")
    after = load(repair / "state_out.json")
    metrics = after["metrics"]
    new = {k: metrics[key] for k, key in FIELDS.items()}
    old = {k: route["metrics"][k] for k in new}
    for key in new:
        require(math.isfinite(new[key]) and math.isfinite(old[key]), "Invalid metric")
    counters = {k: metrics[k] for k in ("route__drc_errors", "antenna__violating__nets",
                                         "antenna__violating__pins")}
    raw, prior, now, later = {}, {}, {}, {}
    for corner in hp.CORNERS:
        for mode, field in hp.SPECS:
            name = corner+"/"+mode+".rpt"
            before = (original/name).read_bytes()
            raw[name] = sha256(before).hexdigest()
            prior[corner, mode], _ = hp.scan(before, corner, mode, route["corners"][corner][field])
            final = (repair/name).read_bytes()
            later[name] = sha256(final).hexdigest()
            expected = metrics[FIELDS[field]+"__corner:"+corner]
            now[corner, mode], _ = hp.scan(final, corner, mode, expected)
        for flag, name in corners.COUNTERS.items():
            counters[flag+"/"+corner] = metrics[name+"__corner:"+corner]
    for mode, field in hp.SPECS:
        require(new[field] == min(metrics[FIELDS[field]+"__corner:"+c] for c in hp.CORNERS),
                "Aggregate slack differs")
    early, late = prior[choose.FAST, "min"], prior[choose.SLOW, "max"]
    guard, reset = selection["guard_ns"], selection["reset_guard_ns"]
    chosen = choose.select(early, late, guard, reset, paired=True)
    pins = hp.pin_list(chosen)
    hp.same_request(selection, dict(base=route["staged_tree"], src=route["source"],
                    request=route["requested"], report_hashes=raw, paired_window=True,
                    selection_sha256=sha256(pins).hexdigest(), guard_ns=guard, reset_guard_ns=reset,
                    selected=len(chosen), delay_types=dict(Counter(chosen.values())),
                    ports=dict(Counter(p.split("/")[-1].split("[")[0] for p in chosen)),
                    hold_paths=len(early), setup_paths=len(late),
                    below_target=sum(s < .300 for s, _ in early.values()),
                    inputs_sha256={k: route["reported_views"][k] for k in ("nl","def","odb","sdc")}))
    require((evidence/"reserve-pins.txt").read_bytes() == (chip/"reserve-pins.txt").read_bytes() == pins,
            "Different sink list")
    physical = compare_views(chip, run, route, after, chosen)
    per_report = {c+"/"+m: changes(prior[c, m], now[c, m], chosen) for c, m in prior}
    return dict(stage="post-route STA only", variant=route["variant"], version=version,
                source=route["source"], initial=route["metrics"]["initial"], request=route["requested"],
                guard_ns=guard, reset_guard_ns=reset, selected=len(chosen), types=selection["delay_types"],
                cells=physical, before=old, after=new, delta={k: new[k]-old[k] for k in new},
                checks=counters, paths=per_report, before_sha256=raw, after_sha256=later,
                sta_sha256=digest(repair/"state_out.json"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("record", type=Path)
    p.add_argument("paths", type=Path)
    p.add_argument("verified", type=Path, help="original restored route's evidence/verified.json")
    p.add_argument("work", type=Path)
    a = p.parse_args()
    print(json.dumps(analyze(load(a.record), a.paths, load(a.verified), a.work), indent=2, allow_nan=False))
