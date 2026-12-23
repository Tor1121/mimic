# SPDX-License-Identifier: Apache-2.0
"""Reopen the actual XMLs and gate-equivalence results of a single layout."""
import argparse
import json
from pathlib import Path
import re
import sys

from physical import HERE, digest, load, require, views
sys.path.insert(0, str(HERE.parent / "design3/checks"))
import pins

CASES = sorted(["dual_crc_pins.simultaneous_words", "reset_pins.busy_reset", "image_pins.command",
                "image_pins.wrong_length", "image_pins.bad_ethernet", "image_pins.bad_usb"])


def check(work, suite):
    record = views(work)
    meta = work / "evidence"
    require(record == load(meta / "verified.json"), "Layout views changed")
    chip = work / "chip"
    nl = record["verified_sha256"]["nl"]
    folder = meta / suite
    require((folder / "finished").read_text().strip() == suite, "Incomplete suite")
    result = dict(netlist=nl, suite=suite)
    if suite == "commands":
        require((folder / "netlist.sha256").read_text().split() == [nl, "gate_level_netlist.v"],
                "Wrong netlist")
        require(digest(work / "command-chip/test/gate_level_netlist.v") == nl, "Changed gates")
        run = pins.receipt(folder / "tests.xml", CASES)
        require(run["duration_ns"] > 0, "Empty gate test")
        messages = [s.split("cocotb.tb", 1)[1].strip() for s in (folder / "gates.log").read_text().splitlines()
                    if "cocotb.tb " in s and ("COMMAND size=" in s or "RESET both" in s)]
        require(len(messages) == 5, "Missing job or reset trace")
        result.update(run, messages=messages, xml=digest(folder / "tests.xml"))
    elif suite == "gate":
        require(load(folder / "verified.json") == record, "Different gate input")
        tests = folder / "pins"
        run = load(tests / "receipt.json")
        require(run["storage"] == "gates" and run["nl_sha256"] == nl, "Wrong gate netlist")
        require(set(run["checks"]) == {"chip", "features"}, "Missing pin suite")
        counts = {}
        for key, expected in (("chip", 58), ("features", 6)):
            entry = pins.receipt(tests / (key + ".xml"), pins.discovered(chip, key))
            entry["log_sha256"] = digest(tests / (key + ".log"))
            require(entry == run["checks"][key] and entry["passed"] == expected, "Changed " + key)
            counts[key] = expected
        result.update(passed=sum(counts.values()), tests=counts, receipt=digest(tests / "receipt.json"))
    elif suite == "logic":
        require(load(folder / "verified.json") == record, "Different logic input")
        files = (folder / "equivalence.sha256").read_text().splitlines()
        require(len(files) == 3 and files[0].split()[0] == nl and files[-1].split()[0] != nl, "Inputs")
        for line in files:
            sha, filename = line.split(None, 1)
            require(digest(Path(filename)) == sha, "Changed logic input")
        for fill in ("zero", "one", "wrong"):
            cec = folder / (fill + ".cec")
            text = cec.read_text()
            if fill == "wrong":
                require(re.search(r"Verification failed|are NOT EQUIVALENT", text)
                        and "Networks are equivalent" not in text, "Missed planted fault")
            else:
                require("Networks are equivalent" in text, "No equivalence result for " + fill)
            result[fill] = digest(cec)
    else:
        raise ValueError("Unknown suite")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("suite", choices=["gate", "logic", "commands"])
    a = parser.parse_args()
    print(json.dumps(check(a.work.resolve(), a.suite), indent=2))
