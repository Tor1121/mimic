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
REPLY_CASES = sorted("reply_pins." + k for k in ["early_control", "guarded", "independent_ack", "no_ack"])
TRACK_CASES = sorted("tracking_pins." + k for k in
                     ["slow_peer", "fast_peer", "damaged_frame", "damaged_command", "interrupted"])
TRACK_MESSAGES = [
    "TRACK ppm=-2500 fault=clean gap_ps=289312 serial=64",
    "TRACK ppm=2500 fault=clean gap_ps=272594 serial=64",
    "TRACK ppm=-2500 fault=eth gap_ps=289312 serial=0",
    "TRACK ppm=2500 fault=usb gap_ps=None serial=0",
    "TRACK reset at 529, idle CRCs, page and stream",
]
REPLIES = [
    "REPLY delay=0 phase=23 ppm=-750 fault=clean eop_ps=55991043 gap_ps=146170 serial=64",
    "REPLY delay=2 phase=23 ppm=-750 fault=clean eop_ps=55991043 gap_ps=187838 serial=64",
    "REPLY delay=2 phase=9 ppm=750 fault=eth eop_ps=55908426 gap_ps=249621 serial=0",
    "REPLY delay=2 phase=23 ppm=-750 fault=usb eop_ps=55991043 gap_ps=None serial=0",
]


def messages_in(log, suite):
    labels = {"commands": ("COMMAND size=", "RESET both"), "reply": ("REPLY delay=",),
              "tracking": ("TRACK ",)}[suite]
    messages = [s.split("cocotb.tb", 1)[1].strip() for s in log.read_text().splitlines()
                if "cocotb.tb " in s and any(tag in s for tag in labels)]
    if suite == "tracking":
        require(messages == TRACK_MESSAGES, "Changed tracking trace")
    elif suite == "reply":
        messages = [m.replace(".0 serial=", " serial=") for m in messages]
        require(messages == REPLIES, "Wrong K edge, response or serial release")
    else:
        reference = (HERE/"evidence/portable-pins.txt").read_text().splitlines()[:4]
        reset = "RESET both owners busy, mask=0, auxiliary=0, SM1 primary=0xe3ef"
        require(messages == [reset, *reference], "Reset or complete command differs from RTL")
    return messages


def compare_pins(work):
    checks = {}
    for version in ("reply", "board"):
        run = pins.receipt(work/version/"test"/(version+".xml"), REPLY_CASES)
        require(run["duration_ns"] > 0, "No simulated time")
        run["messages"] = messages_in(work/(version+"-pins.log"), "reply")
        checks[version] = run
    require(checks["reply"] == checks["board"], "Plain Host changed the wire job")
    return checks


def tracking_pins(work):
    run = pins.receipt(work/"tracking/test/tracking.xml", TRACK_CASES)
    require(run["duration_ns"] > 0, "No simulated time")
    run["messages"] = messages_in(work/"tracking-pins.log", "tracking")
    return run


def check(work, suite):
    record = views(work)
    meta = work / "evidence"
    require(record == load(meta / "verified.json"), "Layout views changed")
    chip = work / "chip"
    nl = record["verified_sha256"]["nl"]
    folder = meta / suite
    require((folder / "finished").read_text().strip() == suite, "Incomplete suite")
    result = dict(netlist=nl, suite=suite)
    if suite in ("commands", "reply", "tracking"):
        tree = {"commands": "command-chip", "reply": "board-chip", "tracking": "tracking-chip"}[suite]
        require((folder / "netlist.sha256").read_text().split() == [nl, "gate_level_netlist.v"],
                "Wrong netlist")
        require(digest(work / tree / "test/gate_level_netlist.v") == nl, "Changed gates")
        run = pins.receipt(folder / "tests.xml",
                           {"commands": CASES, "reply": REPLY_CASES, "tracking": TRACK_CASES}[suite])
        require(run["duration_ns"] > 0, "Empty gate test")
        messages = messages_in(folder / "gates.log", suite)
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
    parser.add_argument("suite", choices=["gate", "logic", "commands", "reply", "tracking", "rtl", "tracking-rtl"])
    a = parser.parse_args()
    rtl = {"rtl": compare_pins, "tracking-rtl": tracking_pins}
    result = rtl[a.suite](a.work.resolve()) if a.suite in rtl else check(a.work.resolve(), a.suite)
    print(json.dumps(result, indent=2))
