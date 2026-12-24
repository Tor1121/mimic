# SPDX-License-Identifier: Apache-2.0
"""Check the overlay, inventory and optional independent ODB inspection."""
import argparse
import json
from pathlib import Path
import re

from runtime import file_hash
import stage


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(pairs) == len(result), "Duplicate audit field")
        return result
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def integers(row, length):
    return isinstance(row, list) and len(row) == length and all(type(n) is int for n in row)


def validate(report):
    require(set(report) == {"status", "inspect_only", "original", "overlay", "input_odb",
                            "geometry", "counts", "records", "net_count", "guide_count"},
            "Incomplete or unexpected audit fields")
    require(report["status"] == "applied" and report["inspect_only"] is False,
            "Expected a successful edit pass")
    grid = report["geometry"]
    require(set(grid) == {"instance", "sram_box", "right", "top", "pitch", "dbu_per_micron"}
            and integers(grid["sram_box"], 4) and isinstance(grid["instance"], str)
            and grid["instance"], "Missing geometry")
    require(all(type(grid[k]) is int and grid[k] > 0
                for k in ("right", "top", "pitch", "dbu_per_micron")), "Invalid grid")
    a, b, c, d = grid["sram_box"]
    right, top, p = grid["right"], grid["top"], grid["pitch"]
    require(0 <= a < p and 0 <= b < p and right % p == top % p == 0
            and right-p < c <= right and top-p < d <= top, "Inconsistent SRAM bounds")
    records = report["records"]
    require(isinstance(records, dict) and type(report["net_count"]) is int
            and report["net_count"] >= max(1, len(records)), "Missing nets")
    counts = dict(outside=report["net_count"]-len(records), rim=0, special=0,
                  detour=0, preserve=0, reject=0)
    n = 0
    for name, record in records.items():
        keys = {"kind", "special", "deep", "action", "blocked", "iterms", "bterms"}
        require(name and isinstance(record["blocked"], list) and record["blocked"]
                and type(record["special"]) is bool
                and isinstance(record["kind"], str) and record["kind"], "Invalid net")
        require(isinstance(record["iterms"], list) and isinstance(record["bterms"], list)
                and all(isinstance(pin, list) and len(pin) == 2
                        and all(isinstance(s, str) and s for s in pin) for pin in record["iterms"])
                and all(isinstance(s, str) and s for s in record["bterms"]), "Invalid terminals")
        deep = protected = False
        for row in record["blocked"]:
            n += 1
            require(set(row) == {"box", "layers", "congested", "deep", "jumper", "terminal"}
                    and integers(row["layers"], 2) and integers(row["box"], 4)
                    and all(type(row[k]) is bool for k in ("congested", "jumper", "terminal")),
                    "Incomplete guide")
            x, y, X, Y = row["box"]
            require(x < right and y < top and x < X and y < Y, "Outside guide")
            inside = x < c-p and y < d-p and X > a+p and Y > b+p
            require(row["deep"] is inside, "Inconsistent depth")
            deep |= inside
            protected |= row["jumper"] or row["terminal"]
        special = record["special"] or record["kind"] in ("POWER", "GROUND", "SUPPLY")
        require(not (special and deep), "Special net inside SRAM")
        if special or protected:
            keys.add("all_guides_sha256")
            require(digest(record.get("all_guides_sha256")), "Missing frozen net digest")
        expect = "special" if special else "preserve" if protected else "detour" if deep else "rim"
        require(set(record) == keys and record["action"] == expect and record["deep"] is deep,
                f"Inconsistent net decision on {name}")
        counts[expect] += 1
    require(report["counts"] == counts and all(type(v) is int for v in report["counts"].values())
            and type(report["guide_count"]) is int and report["guide_count"] >= max(n, 1),
            "Counts disagree")


def verify(source, overlay, audit, repair, capture=None, inspection=None):
    require((capture is None) == (inspection is None), "Provide both the ODB and its inspection")
    manifest = stage.stage(source, overlay, check=True)
    report = load(audit)
    validate(report)
    require(report["original"] == stage.ORIGINAL and report["overlay"] == manifest["overlay"],
            "Wrong overlay")
    expected = load(repair)["state_in"]["odb"]
    require(digest(expected) and report["input_odb"] == expected, "Wrong repair input")
    if capture is not None:
        require(file_hash(capture) == expected, "Different captured ODB")
        repeat = load(inspection)
        require(json.dumps(repeat, sort_keys=True) ==
                json.dumps(dict(report, status="inspected", inspect_only=True), sort_keys=True),
                "Inspection does not reproduce the original inventory")
    return dict(input_odb=expected, overlay=manifest["overlay"], counts=report["counts"],
                audit_sha256=file_hash(audit), checked_capture=capture is not None)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "overlay", "audit", "repair"):
        p.add_argument(key, type=Path)
    p.add_argument("--capture", type=Path)
    p.add_argument("--inspection", type=Path)
    print(json.dumps(verify(**vars(p.parse_args())), indent=2))
