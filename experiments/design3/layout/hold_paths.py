# SPDX-License-Identifier: Apache-2.0
"""Inspect six printed path lists without assuming their order or inferring missing slack."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from restore import CURRENT, LEGACY, load, require, toolchain
from reserve import choose

SPECS = (("min", "hold_ns"), ("max", "setup_ns"))
HOLD = .330
RESET = .400
CORNERS = (choose.FAST, "nom_typ_1p20V_25C", choose.SLOW)


def scan(raw, corner, mode, expected, per_group=1000):
    """Read every path. Recover the endpoint from the first data arrival line."""
    head, *parts = raw.decode().split("Startpoint: ")
    require(f"report_checks -path_delay {mode} " in head and f" {corner} Corner " in head,
            f"Different report {corner}/{mode}")
    values = {}
    groups = {}
    for block in parts:
        body, marker, _ = block.partition("data arrival time")
        require(marker and f"\nPath Type: {mode}\n" in body, "Missing data path or wrong analysis")
        group, = re.findall(r"\nPath Group: (\S+)\n", body)
        pin, cell = body.rstrip().splitlines()[-2].split()[-2:]
        require(cell.startswith("(") and cell.endswith(")") and pin not in values,
                "Duplicate endpoint or missing cell")
        slack, = re.findall(r"\n\s*([-+]?\d+\.\d+)\s+slack \((?:MET|VIOLATED)\)", block)
        value = float(slack)
        values[pin] = value, cell[1:-1]
        groups.setdefault(group, []).append(value)
    require(set(groups) == {"clk", "asynchronous"} and all(len(row) == per_group for row in groups.values()),
            "Missing check group or incomplete path list")
    require(abs(min(s for s, _ in values.values())-expected) <= .000001, "Wrong worst slack")
    detail = {name: dict(paths=len(row), min_ns=min(row), max_ns=max(row),
                         decreases=sum(a>b for a, b in zip(row, row[1:])))
              for name, row in groups.items()}
    return values, detail


def combine(tables):
    """Keep the smallest printed value for each pin across the three corners."""
    result = {}
    for table in tables:
        for pin, (slack, cell) in table.items():
            previous, kind = result.get(pin, (slack, cell))
            require(kind == cell, "Different endpoint type at "+pin)
            result[pin] = min(slack, previous), cell
    return result


def pin_list(selected):
    return "".join(f"{pin} {selected[pin]}\n" for pin in sorted(selected)).encode()


def same_request(original, proposed):
    for field in ("base", "src", "request", "report_hashes", "selection_sha256", "selected",
                  "guard_ns", "reset_guard_ns", "delay_types", "ports", "hold_paths",
                  "setup_paths", "below_target", "paired_window"):
        require(original[field] == proposed[field], "Different hold request "+field)
    require(all(original["inputs_sha256"][k] == h for k,h in proposed["inputs_sha256"].items()),
            "Changed starting layout")


def evaluate(early, late, choices, all_choices):
    """Report measured conflicts. An unprinted setup margin remains unknown."""
    by_type = {}
    for kind in sorted(set(choices.values())):
        pins = [p for p, k in choices.items() if k == kind]
        setups = [late[p][0] for p in pins if p in late]
        by_type[kind] = dict(selected=len(pins), hold_min_ns=min(early[p][0] for p in pins),
                             setup_min_ns=min(setups, default=None),
                             setup_missing=len(pins)-len(setups))
    visible = sorted(choices.keys() & late.keys(), key=lambda p: (late[p][0], p))
    def describe(pin):
        return dict(pin=pin, hold_ns=early[pin][0], setup_ns=late[pin][0], delay=choices[pin])
    return dict(by_type=by_type, setup_seen=len(visible), setup_missing=len(choices)-len(visible),
                tightest_setup=describe(visible[0]) if visible else None,
                below_1p200_ns=[describe(pin) for pin in visible if late[pin][0] < 1.2],
                different_when_using_all_corners=sorted(
                    p for p in set(choices) | set(all_choices) if choices.get(p) != all_choices.get(p)))


def run(route, paths, selection=None, *, historical=False):
    version = toolchain(route)
    require(version == (LEGACY if historical else CURRENT), "Different tool version")
    require(route["phase"] == "post-route" and route["tool_exit"] == 0, "Incomplete route")
    m = route["metrics"]
    require(m["request"] == route["requested"], "Changed placement setting")
    for key in ("nl", "def"):
        require(route["reported_views"][key] == m[key+"_sha256"], "Unmatched view "+key)
    sta, = paths.rglob("*-openroad-stapostpnr")
    tables, detail, hashes = {}, {}, {}
    for corner in CORNERS:
        for mode, metric in SPECS:
            name = f"{corner}/{mode}.rpt"
            raw = (sta/name).read_bytes()
            hashes[name] = sha256(raw).hexdigest()
            tables[corner, mode], detail[name] = scan(raw, corner, mode, route["corners"][corner][metric])
    early, late = tables[choose.FAST, "min"], tables[choose.SLOW, "max"]
    whole = [combine(tables[c, mode] for c in CORNERS) for mode, _ in SPECS]
    # Do not change the selection rule or feed the experiment back to the layout.
    chosen = choose.select(early, late, HOLD, RESET, paired=True)
    combined = choose.select(*whole, HOLD, RESET, paired=True)
    candidate = dict(base=route["staged_tree"], src=route["source"], request=route["requested"],
                     report_hashes=hashes, selection_sha256=sha256(pin_list(chosen)).hexdigest(),
                     inputs_sha256={k: route["reported_views"][k] for k in ("nl","def","odb","sdc")},
                     guard_ns=HOLD, reset_guard_ns=RESET, paired_window=True,
                     hold_paths=len(early), setup_paths=len(late),
                     below_target=sum(s < .300 for s, _ in early.values()),
                     selected=len(chosen), delay_types=dict(Counter(chosen.values())),
                     ports=dict(Counter(p.split("/")[-1].split("[")[0] for p in chosen)))
    if selection:
        same_request(load(selection/"selection.json"), candidate)
        require((selection/"reserve-pins.txt").read_bytes() == pin_list(chosen),
                "Pin list does not match the archived hold job")
    return dict(variant=route["variant"], toolchain_version=version, initial=m["initial"],
                checked_repair=bool(selection), reports=detail, request=candidate,
                across_corners=evaluate(*whole, chosen, combined))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("record", type=Path, help="summary generated by explore.py")
    p.add_argument("paths", type=Path, help="unpacked paths for that route")
    p.add_argument("--selection", type=Path, help="evidence folder of the corresponding hold job")
    p.add_argument("--historical", action="store_true")
    a = p.parse_args()
    record = run(load(a.record), a.paths, a.selection, historical=a.historical)
    print(json.dumps(record, indent=2, sort_keys=True))
