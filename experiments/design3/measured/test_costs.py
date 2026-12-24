# SPDX-License-Identifier: Apache-2.0
"""Check the published tables independently, including the sign of a removal."""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

import pytest

HERE = Path(__file__).resolve().parent
IDENTITY = json.loads((HERE.parent / "identity.json").read_bytes())
README = (HERE / "README.md").read_text()
MATCH = {
    "Ordinary FIFO transfer with spare bits": "without-fifo",
    "EXEC_STALLED for a waiting child": "without-status",
    "Both optional changes together": "without-pair",
    "MOV PINS gating": "without-mov",
    "V0 disable of the later opcodes": "without-v0",
    "INSTR read at the program counter": "without-read",
    "Child runs while disabled": "without-force",
    "Preserve delay across a force": "without-delay",
    "Retired IRQ wait with separate flag poll": "without-irq",
    "Hypothetical single issue suppressed by restart": "one-restart",
    "E2 clears abandoned delay on watchdog timeout": "e2",
}
CORNERS = {"slow", "typ", "fast"}


def read(name):
    return json.loads((HERE / (name + ".json")).read_bytes(), parse_float=Decimal)


def table(doc, header):
    lines = doc.splitlines()
    first = lines.index(header)
    assert lines[first + 1] == "| --- |" + " ---: |" * (header.count("|") - 2)
    rows = {}
    for line in lines[first + 2:]:
        if not line.startswith("|"):
            break
        assert line.endswith("|")
        name, *cells = [s.strip() for s in line[1:-1].split("|")]
        assert name not in rows
        rows[name] = cells
    return rows


def digest(s):
    assert re.fullmatch(r"[0-9a-f]{64}", s)


def measurements(doc, maps, prices):
    assert prices["full"] == sha256((HERE / "maps.json").read_bytes()).hexdigest()
    assert maps["scope"] == prices["scope"]
    timing = HERE.parent / "immediate" / "timing.tcl"
    assert maps["timing_tcl_sha256"] == sha256(timing.read_bytes()).hexdigest()
    baseline = maps["maps"]
    assert set(baseline) == set(prices["generic"]) == {"c2", "e1"}
    assert set(prices["experiments"]) == set(MATCH.values())
    points = {}
    for key, row in (baseline | prices["experiments"]).items():
        digest(row["sm_sha256"])
        assert row["tool"] == baseline["e1"]["tool"] and row["clock_gates"] == 2
        for value in row["sha256"].values():
            digest(value)
        if key in baseline:
            assert row["src"] == IDENTITY["variants"][key]["src"]
            assert set(row["sha256"]) == {"mapped.v", "slow.log", "typ.log", "fast.log"}
            corners = row["slack_ns"]
            assert set(corners) == CORNERS
            for corner in corners.values():
                for check in ("setup", "hold"):
                    assert corner["all_" + check] == min(
                        corner[group + "_" + check] for group in ("pins", "gate", "register", "memory"))
            slacks = [min(rec["all_" + k] for rec in corners.values()) for k in ("setup", "hold")]
            gates = prices["generic"][key]
        else:
            assert row["name"] == key and set(row["sha256"]) == CORNERS | {"netlist"}
            assert set(row["setup_ns"]) == set(row["hold_ns"]) == CORNERS
            slacks = [min(row[k].values()) for k in ("setup_ns", "hold_ns")]
            gates = row["generic"]
        points[key] = (gates, row["ff"], row["logic_um2"], *slacks)
    figures = table(doc, "| Machine | Generic gates | Flip-flops | Mapped cells | Area (µm²) | Worst setup (ns) | Worst hold (ns) |")
    assert set(figures) == {"C2", "E1", "E2"}
    for key in figures:
        label = key.lower()
        gates, ff, area, setup, hold = points[label]
        cells = (baseline | prices["experiments"])[label]["cells"]
        assert figures[key] == [f"{gates:,}", str(ff), f"{cells:,}", f"{area:,.4f}",
                                f"{setup:+.6f}", f"{hold:+.6f}"]
    growth = (points["e1"][2] / points["c2"][2] - 1) * 100
    assert f"area grew by {growth:.2f}%" in doc
    assert f"**{4 * (points['e1'][1] - points['c2'][1]) + 2} programmable" in doc
    deltas = table(doc, "| Behaviour included | Δ gates | Δ FF | Δ µm² | Δ setup ns | Δ hold ns |")
    assert deltas.keys() == MATCH.keys()
    for title, name in MATCH.items():
        present, absent = (("e1", name) if name.startswith("without-") else (name, "e1"))
        diff = [a - b for a, b in zip(points[present], points[absent], strict=True)]
        cols = ("generic", "ff", "um2", "setup_ns", "hold_ns")
        assert diff == [prices["experiments"][name]["increment_" + k] for k in cols]
        signed = [f"{x:+}" if x else "0" for x in diff[:2]]
        signed += [f"{diff[2]:+.4f}", f"{diff[3]:+.6f}", f"{diff[4]:+.6f}"]
        assert deltas[title] == [v.replace("-", "−") for v in signed]


def test_published_costs():
    measurements(README, read("maps"), read("prices"))


@pytest.mark.parametrize("change", ("column", "direction", "drop", "source", "slack", "comparison"))
def test_reject_damaged_report(change):
    maps, prices, doc = read("maps"), read("prices"), README
    variants = prices["experiments"]
    if change == "column":
        doc = doc.replace("Δ hold ns", "Δ setup ns")
    elif change == "direction":
        doc = doc.replace("−0.308570", "+0.308570")
    elif change == "drop":
        doc = "\n".join(line for line in doc.splitlines() if "Both optional changes together |" not in line)
    elif change == "source":
        maps["maps"]["e1"]["src"] = maps["maps"]["c2"]["src"]
    elif change == "slack":
        variants["without-irq"]["setup_ns"]["fast"] = Decimal("-0.000001")
    else:
        variants["one-restart"]["increment_generic"] *= -1
    with pytest.raises((ValueError, AssertionError)):
        measurements(doc, maps, prices)


def test_witnesses_and_proof_inputs():
    ids = IDENTITY["variants"]
    for label, parent, common, zero, extra in (
        ("a", IDENTITY["parent_src"], 5418, 37, 172),
        ("c2", ids["c2"]["src"], 5608, 3, 16),
    ):
        r = read(label + "-off")
        assert r["reference"] == parent and r["trial"] == ids["e1"]["src"]
        assert r["common_state"] == common and r["controls"] == zero and r["arbitrary_state"] == extra
        assert r["separate_selectors"] and r["memory_command"] == 94
        assert r["zero"] == r["one"] == {"witnesses": 3, "induction": True}
        digest(r["miter_sha256"])
    redir = read("redirect")
    for label in ("e1", "e2"):
        assert redir[label] == ids[label]["src"]
    assert set(redir["machines"]) == set("0123")
    for sm in redir["machines"].values():
        assert sm["state"] == 266 and sm["outputs"] == 28
        assert sm["fills"] == ["zero", "one"]
        assert sm["witnesses_per_fill"] == [
            "poll", "forced WAIT 1 IRQ4 with IRQ6 high", "release IRQ4 with all others high"]
        digest(sm["proof"])
    writes = read("writes")
    assert set(writes) == {k + f for k in ("levels", "queue") for f in ("-03", "-43")}
    for trial, row in writes.items():
        assert row["cases"] == (512 if trial.startswith("levels") else 64)
        assert row["off_control"] == ("identical" if trial.endswith("-03") else "rejected")
        digest(row["sha256"])


def test_three_frame_property_record():
    proof = read("properties")
    assert proof["frames"] == 3 and proof["solver"] == "bitwuzla"
    assert proof["rtl"] == read("maps")["maps"]["e1"]["sm_sha256"]
    for field, path in (("harness", "properties.py"), ("reference", "observations.vh")):
        assert proof[field] == sha256((HERE / path).read_bytes()).hexdigest()
    assert set(proof["covers"]) == {
        "suppressed", "direction", "peek", "indexed", "force", "child", "wait", "paused"}
    machines = {f"sm{sm}" for sm in range(4)}
    failures = {
        "bypass", "direction", "stale", "side", "fifo", "peek", "child", "stalled", "irq", "delay"}
    cases = proof["checks"]
    assert set(cases) == machines | failures
    for h in cases.values():
        digest(h)
    # Each clean input file is the same. The four IDs are synthesis parameters.
    assert len({cases[key] for key in machines}) == 1
    assert len(set(cases.values())) == 1 + len(failures)
