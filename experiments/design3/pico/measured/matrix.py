# SPDX-License-Identifier: Apache-2.0
"""Reconcile every archived row with five independent chip replays."""
import argparse
from collections import Counter, defaultdict
import csv
from io import StringIO
import json
from pathlib import Path

import evidence as E

CHIPS = ("main", "candidate-A", "C2", "E1", "D2")
HEADER = ["source", "probe", "row", "prior", "alternative", "pico", *CHIPS,
          "different", "host_idle", "evidence"]
DECIMAL = {"D3T", "TXSTALL", "delay", "IN", "restart"}
ORDER = ["corners", "IN", "random", "reserved", "TXSTALL", "D3", "D3S", "D3E",
         "D3X", "D3T", "restart", "delay", "D3P", "D3F2"]
LABELS = {
    "corners": "Dec 7 · FIFO corners",
    "IN": "Dec 7 · IN stalled",
    "random": "Dec 8 · programs, inferred",
    "reserved": "Dec 13 · reserved words",
    "TXSTALL": "Dec 22 · TXSTALL",
    "D3": "D3 · output and other instructions",
    "D3S": "D3S · STATUS, PULL, joins",
    "D3E": "D3E · counts, IRQ, FIFO",
    "D3X": "D3X · interruptions",
    "D3T": "D3T · relative issue timing",
    "restart": "Restart · PC parity",
    "delay": "Delay · injected NOP",
    "D3P": "D3P · side-set and branches",
    "D3F2": "D3F2 · GPIO2 feedback",
}
CODES = {"Y": "Yes", "R": "Reserved", "W": "Width", "H": "Host"}


def support(row):
    if row.group == "corners":
        return "published"  # original account plus the executable cases
    if row.group == "IN":
        return "transcribed"
    if row.group == "random":
        return "inferred"
    return "printout"


def impact(group, key):
    """Impact of an observed difference on an unassisted program.

    No default for unknown differences. Add an explanation for each new case.
    """
    if group == "D3":
        if key in {"readback", "remap", "set-remap", "reselect", "zero-width",
                   "disabled", "reenabled", "forced31"}:
            return "H"
        if key in {"op3", "indexed", "indexed-data", "movdirs", "wait-jmp1"}:
            return "R"
        if key == "side7":
            return "W"
        if key.startswith("sel") or key in {
            "suppress", "above-shift", "stopped", "idle-latch", "hold-set", "mov", "hold-mov",
            "hold-dirs", "hold-setdirs", "switch-plane", "replace-mask", "left-suppressed",
            "side-suppressed", "live-set", "live-mov", "live-setdirs", "live-outdirs",
            "out-stall", "stall-side", "after-side",
        }:
            return "Y"
    if group == "D3E":
        if key in ("small-6", "small-7"):
            return "W"
        if key.startswith("fifo-") and key != "fifo-00":
            return "R"
    if group == "D3P":
        return "Y" if key.startswith(("dirs-", "levels-")) else "H"
    if group in {"D3T", "D3X", "restart", "delay"}:
        return "H"
    if group == "D3F2":
        return "Y"
    if group == "reserved" and key in ("I", "I'"):
        return "R"
    raise ValueError(f"unclassified mismatch for {group} {key}")


def encode(group, value):
    if value is None:
        return "-"
    if group == "random":
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    values = value if isinstance(value, (list, tuple)) else (value,)
    return " ".join(str(x) if group in DECIMAL else f"{x:08x}" for x in values)


def decode(group, text):
    if group == "random":
        return json.loads(text)
    values = tuple(int(x, 10 if group in DECIMAL else 16) for x in text.split())
    if group in ("TXSTALL", "D3T", "D3S", "IN"):
        return values
    value, = values
    return value


def load_trace(path, chip):
    rows = {}
    for f in sorted(path.glob("*.json")):
        group = "random" if f.stem.startswith("random-") else f.stem
        label, data = json.loads(f.read_bytes())
        if label != chip:
            raise ValueError(f"mixed chip data in {path}")
        for key, val in data.items():
            if (group, key) in rows:
                raise ValueError(f"duplicate observation {group} {key}")
            rows[group, key] = tuple(val) if isinstance(val, list) else val
    return rows


def required_labels():
    recent = ("test_programs[D3]", "test_programs[D3E]", "test_programs[D3X]", "test_programs[D3P]",
              "test_status", "test_feedback", "test_counter", "test_timing")
    earlier = ("test_corners", "test_reserved", "test_debug",
               "test_input[1-False]", *(f"test_input[{d}-{b}]" for d in (3, 4, 5) for b in (False, True)),
               *(f"test_random_program[{i}]" for i in range(300)))
    return {f"replay_pico.py::{name}" for name in recent} | {f"replay_older.py::{name}" for name in earlier}


def read_receipt(path):
    return check_receipt(path.read_text().splitlines(), path)


def check_receipt(logs, path):
    ids, chips, clocks = set(), 0, 0
    for rec in logs:
        label, n, cycles, status = rec.split("\t")
        if label in ids or status != "identical" or int(n) < 1 or int(cycles) < 1:
            raise ValueError(f"failed or duplicate replay {rec!r}")
        ids.add(label)
        chips += int(n)
        clocks += int(cycles)
    if len(ids) != 318 or chips != 352 or ids != required_labels():
        raise ValueError(f"incomplete chip run in {path}, {len(ids)} tests")
    return len(ids), chips, clocks


def rows_from_table(table):
    records = csv.DictReader(StringIO(table), delimiter="\t")
    if records.fieldnames != HEADER:
        raise ValueError("ledger header changed")
    outputs = {c: {} for c in CHIPS}
    for rec in records:
        tag, key = rec["probe"], rec["row"]
        for chip in CHIPS:
            if (tag, key) in outputs[chip]:
                raise ValueError("duplicate ledger row")
            outputs[chip][tag, key] = decode(tag, rec[chip])
    return outputs


def compare(rows, outputs):
    allkeys = {(row.group, row.key) for row in rows}
    assert set(outputs) == set(CHIPS)
    for chip, answers in outputs.items():
        if set(answers) != allkeys:
            missing = sorted(set(answers) ^ allkeys)
            raise ValueError(f"{chip} has {len(missing)} missing or extra answers including {missing[0]}")
    by_group = defaultdict(Counter)
    writer = StringIO()
    writer.write("\t".join(HEADER) + "\n")
    for row in rows:
        tag, key = row.group, row.key
        values = [outputs[c][tag, key] for c in CHIPS]
        diff = [chip for chip, val in zip(CHIPS, values, strict=True) if not E.same(tag, val, row.observed)]
        code = impact(tag, key) if diff else "-"
        by_group[tag]["rows"] += 1
        by_group[tag].update(diff)
        if diff:
            by_group[tag][code] += 1
        for chip in diff:
            by_group[tag][chip, code] += 1
        fields = [row.source, tag, key, *(encode(tag, v) for v in
                  (row.prediction, row.alternative, row.observed, *values)),
                  ",".join(diff) or "-", code, support(row)]
        writer.write("\t".join(fields) + "\n")
    return writer.getvalue(), by_group


def summary(by_group):
    assert set(by_group) == set(ORDER)
    text = ["| Pico observations | Rows | " + " | ".join(CHIPS) + " | Can a difference affect unattended code? |",
            "| --- | ---: |" + " ---: |" * len(CHIPS) + " --- |"]

    def add(label, counter):
        n = counter["rows"]
        scores = [f"{n - counter[c]} / {counter[c]}" for c in CHIPS]
        effects = ", ".join(v for k, v in CODES.items() if counter[k]) or "—"
        text.append("| " + " | ".join([label, str(n), *scores, effects]) + " |")

    for tag in ORDER:
        add(LABELS[tag], by_group[tag])
    add("**All observations**", sum(by_group.values(), Counter()))
    add("Excluding inferred program rows", sum((v for k, v in by_group.items() if k != "random"), Counter()))
    add("Of which the two supplied files", sum((by_group[g] for g in ORDER[5:]), Counter()))
    add("Of which text printouts", sum((by_group[g] for g in ORDER[3:]), Counter()))
    return "\n".join(text)


def impacts(by_group):
    total = sum(by_group.values(), Counter())

    def counts(code):
        values = [str(total[profile, code]) for profile in CHIPS]
        return ", ".join(values[:-1]) + " and " + values[-1]

    return (f"In column order ({', '.join(CHIPS)}), **{counts('Y')}** of the differing rows\n"
            f"could affect a supported program with an idle host. Reserved words account\n"
            f"for {counts('R')} rows, oversized widths for {counts('W')}, and\n"
            f"host intervention or observation alone for {counts('H')}.")


def native_receipt(path):
    rows = ["chip\ttest\tinstances\tclocks\tstatus"]
    for chip in CHIPS:
        files = (path / (chip + ".tsv")).read_text().splitlines()
        check_receipt(files, chip)
        rows.extend(f"{chip}\t{line}" for line in sorted(files))
    return "\n".join(rows) + "\n"


def verify(path):
    outputs = {c: load_trace(path / c, c) for c in CHIPS}
    raw, result = compare(E.archive(), outputs)
    for chip in CHIPS:
        n, chips, clocks = read_receipt(path / (chip + ".tsv"))
        print(f"{chip} {n} tests, {chips} chip instances, {clocks:,} clocks")
    print(summary(result))
    total = sum(result.values(), Counter())
    for chip in CHIPS:
        print(chip, {k: total[chip, k] for k in CODES})
    return raw


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("runs", type=Path)
    args = cmd.parse_args()
    generated = verify(args.runs)
    receipt = native_receipt(args.runs)
    with (args.runs / "native.tsv").open("x") as f:
        f.write(receipt)
    if receipt != (E.HERE / "native.tsv").read_text():
        raise SystemExit("test inventory or clocks differ from archived native.tsv")
    with (args.runs / "rows.tsv").open("x") as f:
        f.write(generated)
    if generated != (E.HERE / "rows.tsv").read_text():
        raise SystemExit("replay differs from archived rows.tsv")
