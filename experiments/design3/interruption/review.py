# SPDX-License-Identifier: Apache-2.0
"""Predict or check a complete D3J capture. Never reads an earlier experiment."""
import argparse
import json
from pathlib import Path

from check import group, require
from followup import CTRL, LENGTHS, probe
from rule import Bus, Rule

MODULUS = 29 * 31 * 32


class Pulsed(Bus):
    def pulse(self):
        self.write(CTRL, 0x303)
        self.write(CTRL, 0)


def forecast(rule=Rule()):
    rows = []
    probe(Pulsed(rule, pause=96), lambda k,v: rows.append((k,v)))
    require(len(rows) == len(dict(rows)) == 68, "Unexpected observation count")
    return dict(rows)


def lag(rows, case):
    """Recover one common residue from the three coprime rings and test parity."""
    residues = {n:rows[f"pc{n:02d}-{case}"] for n in LENGTHS}
    if any(v >= n for n,v in residues.items()):
        return None
    value, step = 0, 1
    for length in (29, 31, 32):
        while value % length != residues[length]:
            value += step
        step *= length
    return value if value % 2 == residues[2] else None


def read(text, want):
    require(all(not line.lstrip().startswith("D3J") or line.startswith("D3J ")
                for line in text.splitlines()), "Broken D3J line")
    rows = group(text, "D3J", len(want))
    require(list(rows) == list(want), "Different names or ordering")
    controls = [k for k in want if k.endswith(("-none", "-offset", "-both", "-initial"))
                or k.startswith(("set-", "stopped-")) or k in ("delay-base", "delay-restart")]
    bad = [k for k in controls if rows[k] != want[k]]
    pc = {case:lag(rows, case) for case in ("a", "b", "aaa", "bbb")}
    x = {case:rows["x-" + case] for case in pc}
    errors = {k:["%08x" % v, "%08x" % rows[k]] for k,v in want.items() if v != rows[k]}
    return {"rows":len(rows), "control_failures":bad,
            "pc_lag_mod_28768_or_null_if_inconsistent":pc,
            "x_lag_mod_4294967296":x,
            "differences_predicted_observed":errors}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--predict", action="store_true")
    modes.add_argument("--read", type=Path)
    args = parser.parse_args()
    want = forecast()
    if args.predict:
        print(json.dumps({"predicted":{k:f"{v:08x}" for k,v in want.items()}}, indent=2))
    else:
        try:
            summary = read(args.read.read_text(), want)
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(summary, indent=2))
        raise SystemExit(1 if summary["differences_predicted_observed"] else 0)
