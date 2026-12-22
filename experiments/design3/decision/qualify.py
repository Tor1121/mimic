# SPDX-License-Identifier: Apache-2.0
"""Rebuild the digital record and at least three physical certificates from raw checks."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import compare
import certify
import dossier
from restore import require


def encode(document):
    return (json.dumps(document, indent=2, allow_nan=False) + "\n").encode()


def join(digital, routes):
    """Check the common design identity before comparing timing or ranking placements."""
    variant = digital["variant"]
    require(variant in ("c2", "d2"), "Unexpected design")
    reference = dossier.VARIANTS[variant]
    require(digital["complete"] is True and set(digital["checks"]) == set(dossier.PLAN),
            "Incomplete digital evidence")
    require(all(digital[k] == reference[k] for k in ("tree", "src")), "Different digital source")
    require(len(routes) >= 3, "Need three layouts")
    suites = sorted(json.loads((compare.LAB/"layout/post-suites.json").read_bytes()))
    for row in routes:
        require(row["variant"] == variant and row["src"] == digital["src"]
                and row["staged_tree"] == digital["tree"], "Mixed digital and physical inputs")
        require(row["post_suites"] == suites, "Incomplete layout plan")
        require(not row.get("unverified"), "Unverified layout")
    verdict = compare.assess.decide(routes)
    require(verdict["physical_bar"], "No passing set")
    return verdict


def rebuild(downloads, variant, chip, layouts):
    digital = dossier.run(downloads, variant, chip, dossier.PLAN)
    routes = [certify.certify(root) for root in layouts]
    verdict = join(digital, routes)
    outputs = {"digital.json": encode(digital)}
    with TemporaryDirectory() as folder:
        reports = []
        for i, row in enumerate(routes):
            filename = f"{variant}-{i+1}.json"
            outputs[filename] = encode(row)
            path = Path(folder)/filename
            path.write_bytes(outputs[filename])
            reports.append(path)
        summary = compare.build(reports)
        latest = summary["groups"][-1]
        pick = routes[verdict["recommended"]]
        require(latest["checked"] and latest["name"] == variant.upper()
                and latest["recommended_initial"] == pick["initial"]
                and latest["smallest_setup_ns"] == verdict["minimum_setup_ns"]
                and latest["smallest_hold_ns"] == verdict["minimum_hold_ns"],
                "Inconsistent comparison")
    outputs["figures.json"] = encode(summary)
    outputs["decision.json"] = encode(dict(
        variant=variant, staged_tree=digital["tree"], physical=verdict,
        reports=[r.name for r in reports], recommended=reports[verdict["recommended"]].name,
        files={filename: sha256(data).hexdigest() for filename, data in outputs.items()}))
    return outputs


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("downloads", type=Path, help="Root for the ten digital result folders")
    p.add_argument("variant", choices=["c2", "d2"])
    p.add_argument("chip", type=Path, help="Fresh staging of this circuit")
    p.add_argument("out", type=Path, help="New directory for all records and the comparison")
    p.add_argument("layouts", type=Path, nargs="+", help="One root per placement")
    a = p.parse_args()
    require(not a.out.exists(), "Output already exists")
    outputs = rebuild(a.downloads.resolve(), a.variant, a.chip.resolve(), a.layouts)
    a.out.mkdir()
    for name, data in outputs.items():
        (a.out/name).write_bytes(data)
    print(outputs["decision.json"].decode(), end="")
