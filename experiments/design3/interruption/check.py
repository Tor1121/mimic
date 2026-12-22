# SPDX-License-Identifier: Apache-2.0
"""Test the independent execution rule on the frozen RP2040 records and controls."""
from dataclasses import replace
from hashlib import sha256
from itertools import product
import json
import re

from predict import PICO, predict, restart_pair
from rule import Rule

CAPTURE = PICO / "measured/2026-12-22"
SOURCES = {"raw.txt": "842d99a4eba66a0d857f26f8a3278cf3727069d3047ff03c98daac94ecedf70d",
           "pico-2026-12-22-extra.txt": "daa309680ec212b804d2e4d1f1cf6e7ae72be4d96d08b8630bee8a583838a594"}
TIMING = ["neither restarted, must be 0", "deliberate PC offset, must be 1",
          "only SM0 restarted, 0 means both advanced", "only SM1 restarted, 0 means both advanced",
          "delay held, must be 0", "delay cleared, must be 1", "NOP during delay, 1 means discarded"]


def require(condition, why):
    if not condition:
        raise ValueError(why)


def group(text, tag, length):
    lines = [s for s in text.splitlines() if s.startswith(tag+" ")]
    require(len(lines) == length+2 and lines[0] == f"{tag} RP2040 1"
            and lines[-1] == f"{tag} END {length:03d}", "Incomplete or repeated group")
    rows = {}
    for i, line in enumerate(lines[1:-1], 1):
        match = re.fullmatch(rf"{tag} {i:03d} ([a-z0-9-]+) ([0-9a-f]{{8}})", line)
        require(match and match[1] not in rows, f"Invalid or repeated row {line}")
        rows[match[1]] = int(match[2], 16)
    return rows


def observations():
    texts = []
    for name, digest in SOURCES.items():
        blob = (CAPTURE / name).read_bytes()
        require(sha256(blob).hexdigest() == digest, f"Capture changed: {name}")
        texts.append(blob.decode())
    raw, extra = texts
    timing = {}
    for i, label in enumerate(TIMING, 1):
        hit, = [s for s in extra.splitlines() if s.startswith(label+" ")]
        require(hit in (label+" 0", label+" 1"), "Malformed timing result")
        timing[i] = int(hit[-1])
    branch = group(extra, "D3P", 50)
    return {"D3X":group(raw, "D3X", 62), "D3P":dict(list(branch.items())[20:]), "timing":timing}


def mismatch(actual, reference):
    require(list(actual) == list(reference), "Missing series")
    delta = []
    for group, rows in actual.items():
        require(list(rows) == list(reference[group]), f"Wrong order or labels in {group}")
        for key, value in rows.items():
            if value != reference[group][key]:
                delta.append(f"{group}/{key}")
    return delta


def audit():
    # Make the forecast before opening either file.
    values = predict()
    measured = observations()
    require(not mismatch(values, measured), f"Mismatches: {mismatch(values, measured)}")
    for gap, pause in [(1, 48), (7, 91), (29, 257)]:
        require(values == predict(gap=gap, pause=pause), "Different plateau at a different gap")

    rejected = {}
    for field in ("read_program", "report_child", "force_descends", "replace_child",
                  "retry_every_clock", "retire_before_wait", "keep_delay", "restart_loss"):
        test = replace(Rule(), **{field:0 if field == "restart_loss" else False})
        delta = mismatch(predict(test), measured)
        require(delta, f"Unobserved proposed distinction: {field}")
        rejected[field] = [len(delta), delta[0]]

    # A fitting model need not be unique. Vary independent choices jointly.
    ties = []
    for keep, poll, charge, loss in product([False, True], [False, True], [False, True], [0, 1, 2, 3]):
        policy = Rule(keep_irq=keep, release_poll=poll, charge_delay_tick=charge, restart_loss=loss)
        delta = mismatch(predict(policy), measured)
        require(delta == ([] if loss % 2 else ["timing/3", "timing/4"]), f"Unexpected split {policy}")
        if not delta:
            ties.append([keep, poll, charge, loss])

    for loss in range(32):
        for before, after in [(0, 40), (3, 39), (22, 64)]:
            require(restart_pair(Rule(restart_loss=loss), before, after) == (0, 1, loss%2, loss%2),
                    "Two-position phase does not follow parity")
    return dict(captures=SOURCES, matched={k:len(v) for k,v in measured.items()},
                one_change_errors_and_first_row=rejected,
                family=["keep_irq", "release_poll", "charge_delay_tick", "restart_loss"],
                policies_checked=32, fitting_policies=len(ties), restart_losses_checked=[0, 31])


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
