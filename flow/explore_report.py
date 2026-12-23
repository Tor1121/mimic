#!/usr/bin/env python3
"""Summarise a LibreLane run directory, finished or not.

    flow/explore_report.py runs/wokwi [flow.log]

Prints what the physical build has established so far: cell area at each
stage, the global-routing congestion table, the detailed-routing violation
count per iteration, and timing per corner once it exists.  Used by the
`explore` workflow, which uploads this report at checkpoints while a build is
still running; a build that will never route shows it within the first few
detailed-routing iterations, hours before it would give up.
"""
import glob
import json
import os
import re
import sys


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def step_dirs(run):
    out = []
    for d in sorted(glob.glob(os.path.join(run, "[0-9]*-*"))):
        m = re.match(r"(\d+)-(.*)", os.path.basename(d))
        if m and os.path.isdir(d):
            out.append((int(m.group(1)), m.group(2), d))
    return sorted(out)


def logs(d):
    return "\n".join(read(p) for p in sorted(glob.glob(os.path.join(d, "**", "*.log"), recursive=True)))


def main():
    run = sys.argv[1] if len(sys.argv) > 1 else "runs/wokwi"
    steps = step_dirs(run)
    if not steps:
        print("no steps yet")
        if len(sys.argv) > 2:
            print("\n".join(line[:200] for line in read(sys.argv[2]).strip().splitlines()[-40:]))
        return
    print("## Steps reached")
    t0 = os.path.getctime(steps[0][2])
    for n, name, d in steps:
        done = os.path.exists(os.path.join(d, "state_out.json"))
        print(f"{n:3d} {name:38s} {'done' if done else 'RUNNING/FAILED':15s} +{(os.path.getmtime(d) - t0) / 60:6.1f} min")

    metrics = {}
    for n, name, d in steps:
        s = read(os.path.join(d, "state_out.json"))
        if s:
            try:
                metrics = json.loads(s).get("metrics", metrics)
            except ValueError:
                pass

    print("\n## Area")
    for n, name, d in steps:
        text = logs(d)
        if "yosys-synthesis" in name:
            a = re.findall(r"Chip area for module '\\\w+': ([\d.]+)", text)
            if a:
                print(f"synthesis: {float(a[-1]):,.0f} um^2")
        m = re.findall(r"^\s*Total\s+(\d+)\s+([\d.]+)\s*$", text, re.M)
        u = re.findall(r"utilization:?\s+([\d.]+)", text)
        if m and "fill" not in name:
            print(f"{n:3d} {name:38s} {int(m[-1][0]):7d} cells {float(m[-1][1]):12,.0f} um^2" + (f"  util {u[-1]}" if u else ""))
        if "globalplacement" in name and "skip" not in name:
            for line in re.findall(r"\[INFO GPL-(?:0023|1012|0057)\].*", text)[:3]:
                print("     " + line.strip())

    for n, name, d in steps:
        if name.endswith("globalrouting"):
            text = logs(d)
            print("\n## Global routing")
            for line in re.findall(r"^(?:Metal\d|Total)\s+\d+\s+\d+\s+[\d.]+%.*$", text, re.M)[-4:]:
                print(line.rstrip())
            for line in re.findall(r"\[INFO GRT-00(?:18|22)\].*", text):
                print(line.strip())
        if name.endswith("detailedrouting"):
            text = logs(d)
            v = re.findall(r"\[INFO DRT-0199\]\s+Number of violations = (\d+)", text)
            el = re.findall(r"\[INFO DRT-0267\] cpu time = [\d:]+, elapsed time = ([\d:]+)", text)
            print("\n## Detailed routing")
            print("violations per iteration:", " ".join(v) if v else "(none yet)")
            prog = re.findall(r"Completing (\d+)% with (\d+) violations", text)
            if prog:
                print(f"current iteration: {prog[-1][0]}% with {prog[-1][1]} violations")
            if el:
                print("elapsed per report:", " ".join(el[-8:]))
            last = text.rfind("Viol/Layer")
            if last >= 0:
                print(text[last:last + 400].split("[INFO")[0].rstrip())

    print("\n## Metrics")
    keys = sorted(metrics)
    want = re.compile(
        r"^(design__instance__(area|count|utilization)(__stdcell)?|route__(wirelength|drc_errors|antenna_violation__count)"
        r"|timing__(setup|hold)__(ws|wns|tns)(__corner:.*)?|timing__(setup|hold)_vio__count(__corner:.*)?"
        r"|timing__setup_r2r__ws(__corner:.*)?|design__max_(slew|cap|fanout)_violation__count"
        r"|magic__drc_error__count|klayout__drc_error__count|design__lvs_error__count|antenna__violating__nets"
        r"|power__total|clock__skew__worst_setup)$")
    for k in keys:
        if want.match(k):
            print(f"{k:60s} {metrics[k]}")

    # The repair step routes once for measurement, then discards that route.
    # Its timing is kept apart from the metrics of the flow above.
    for n, name, d in steps:
        trial = read(os.path.join(d, "trial-metrics.json"))
        if trial:
            print("\n## Trial route in", name, "(before repair, not a result of the build)")
            try:
                trial = json.loads(trial)
            except ValueError:
                trial = {}
            for k in sorted(trial):
                if want.match(k) or k.startswith("clock__skew__worst"):
                    print(f"{k:60s} {trial[k]}")
            plan = read(os.path.join(d, "repairs.json"))
            print("repairs chosen:", "yes" if plan else "no, the planner did not finish")

    # which pins break the slew and capacitance limits (slow corner, after routing)
    for n, name, d in steps:
        if "stapostpnr" in name:
            print("\n## Check reports in", name)
            found = sorted(glob.glob(os.path.join(d, "**", "*"), recursive=True))
            print("files:", " ".join(os.path.relpath(f, d) for f in found if os.path.isfile(f))[:1500])
            for f in found:
                if os.path.isfile(f) and "slow" in f and ("check" in os.path.basename(f) or "violator" in os.path.basename(f)):
                    lines = read(f).splitlines()
                    print(f"\n### {os.path.relpath(f, d)} ({len(lines)} lines)")
                    print("\n".join(line[:170] for line in lines[:400]))

    if len(sys.argv) > 2:
        tail = read(sys.argv[2]).strip().splitlines()[-25:]
        print("\n## Tail of the flow log")
        print("\n".join(line[:200] for line in tail))


if __name__ == "__main__":
    main()
