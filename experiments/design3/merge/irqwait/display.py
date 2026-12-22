# SPDX-License-Identifier: Apache-2.0
"""Pack the reviewed shared-pin traces and six Pico snapshots into an offline file."""
from argparse import ArgumentParser
import json
from pathlib import Path

from compare import EXPECTED, HERE, observations, require
from run import sources
from scope import CASES, COLUMNS, OPS, PLANES, check


def verify(data):
    """Check links to the separate RTL replay and the unedited D3Y archive."""
    raw = observations()
    demo = json.loads((HERE / "demo.json").read_bytes())
    require(data["capture_sha256"] == EXPECTED and data["ticks"] == 32, "Wrong capture")
    require(data["src"] == {k: sources()[k] for k in ("main", "c2", "e1")}, "Wrong source")
    cases = data["cases"]
    require(set(cases) == {f"{p}-{op}-auto" for p in PLANES for op in OPS}, "Cases")
    for name, rec in cases.items():
        plane, op, _ = name.split("-")
        require(rec["sample"] == list(raw).index(name)+1 and
                rec["pico"] == f"{raw[name]:08x}", "Wrong D3Y sample")
        require(rec["words"] == ["a442", "e080" if plane == "dirs" else "e000",
                                 "c004" if op == "wait" else "c044", "0003",
                                 {"wait": "38c4", "set": "d804", "irqwait": "d824"}[op],
                                 "0005"], "Word mismatch")
        for key, mode in CASES.items():
            entry = rec[key]
            samples = [list(row) for row in zip(*(entry[x] for x in COLUMNS), strict=True)]
            require(check(samples, plane, op, mode, demo["result"]) == entry, "Trace fields")
            end = demo["result"][mode]["snapshots"][name]
            require((rec["pico"] != end) == (mode == "hold" and op == "irqwait"), "Pico fit")
        require(rec["main"] == rec["c2"] == rec["e1"], "Legacy difference")
        if op != "irqwait":
            require(rec["main"] == rec["enabled"], "Control difference")


def render(data):
    verify(data)
    template = (HERE/"scope.html.in").read_text()
    blob = json.dumps(data, separators=(",", ":"))
    require(template.count("@TRACES@") == 1 and "<" not in blob, "Invalid data marker")
    return template.replace("@TRACES@", blob)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("traces", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.write_text(render(json.loads(args.traces.read_bytes())))
