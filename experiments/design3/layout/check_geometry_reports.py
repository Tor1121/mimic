# SPDX-License-Identifier: Apache-2.0
"""The certificate carries the actual raw overlap count and repeats the geometry audit."""
from copy import deepcopy
import gzip

import pytest

import assess
import certify
import check_assess
from check_feedback_gate import EXAMPLE
from check_restore import write
import dev4
import macro_feedback as mf


def collection(root):
    folder = check_assess.fixture(root)
    p = folder / "physical"
    design = root / "test.def"
    write(design, EXAMPLE["layout"]())
    raw = EXAMPLE["feedback"]()
    write(p / "feedback.txt", raw)
    (p / "checked.def.gz").write_bytes(gzip.compress(design.read_bytes()))
    reviewed = mf.inspect(mf.ORIGINAL, design, p / "feedback.txt", 14)
    write(p / "overlaps.log", "14 overlap entries, on 9 stretches of supply stripe "
          "over a macro's blockage where its layout is empty\n")
    profile = dev4.identify()
    write(p / "supply.sha256", f'{profile["lef_sha256"]}  /kit/{dev4.LEF}\n'
          f'{mf.GDS}  /kit/{dev4.GDS}\n{mf.MAP_HASH}  verif/layout/{mf.MAP}\n')
    proof = reviewed["def_sha256"]
    write(p / "rules.json", dict(dev4.load(p / "rules.json"), def_sha256=proof))
    for path in folder.glob("*/verified.json"):
        row = dev4.load(path)
        row["toolchain"] = profile
        row["verified_sha256"]["def"] = row["timing"]["def_sha256"] = proof
        row["timing"][mf.METRIC] = 14
        row["reported_checks"].update(power=0, overlaps=0)
        row["power"] = dict(toolchain=profile, grid=dev4.load(folder/"grid.json"), resumed=False,
                            lvs_errors=0, illegal_overlaps=14, initial_grid=0, overlap_review=reviewed,
                            feedback_sha256=reviewed["feedback_sha256"])
        write(path, row)
    return folder


def test_certified_counts(tmp_path):
    row = certify.certify(collection(tmp_path))
    assert row["grade"] == "floor"
    saved = deepcopy(row)
    assert assess.checks_pass(row)
    assert row == saved and row[mf.METRIC] == row["checks"]["overlap_entries"] == 14
    assert row["power"]["overlap_review"]["stretches"] == 9
    for field in ("antenna", "antenna_pins", "drc", "open", "design__lvs_error__count", "grid"):
        assert assess.grade(dict(row, **{field: 1})) == "check failed"
    assert assess.grade(dict(row, checks=dict(row["checks"], precheck=9))) == "check failed"
    assert assess.grade(dict(row, checks=dict(row["checks"], magic_outside=1))) == "check failed"
    for field in ("entries", "stretches", "checker_sha256", "map_sha256",
                  "def_sha256", "feedback_sha256", "log_sha256"):
        forged = deepcopy(row)
        forged["power"]["overlap_review"][field] = 32 if field in ("entries", "stretches") else "1"*64
        with pytest.raises(ValueError):
            assess.grade(forged)
    assert row == saved


@pytest.mark.parametrize("fault", ["def", "feedback", "entry", "summary", "map", "spliced"])
def test_reread_physical(tmp_path, fault):
    folder = collection(tmp_path)
    p = folder / "physical"
    if fault == "def":
        (p / "checked.def.gz").write_bytes(gzip.compress((tmp_path / "test.def").read_bytes() + b"\n"))
    if fault == "feedback":
        write(p / "feedback.txt", (p / "feedback.txt").read_text() + "\n")
    if fault == "entry":
        write(p / "feedback.txt", EXAMPLE["feedback"](band=(40000, 41000)))
    if fault == "summary":
        write(p / "overlaps.log", (p / "overlaps.log").read_text() + "FAIL: another kind\n")
    if fault == "map":
        write(p / "supply.sha256", (p / "supply.sha256").read_text().replace(mf.GDS, "f"*64))
    if fault == "spliced":
        for path in folder.glob("*/verified.json"):
            info = dev4.load(path)
            info["timing"][mf.METRIC] = info["power"]["illegal_overlaps"] = 0
            write(path, info)
    with pytest.raises(ValueError):
        certify.certify(folder)


@pytest.mark.parametrize("suffix", [
    ' box 1600 69000 1800 69200 feedback  add "Other warning" medium',
    '\nbox 1600 69000 1800 69200\n',
    '\nfeedback  add "Other warning" medium\n',
    ' unexpected',
])
def test_extra_command(tmp_path, suffix):
    design, text = tmp_path/"trial.def", tmp_path/"feedback.txt"
    write(design, EXAMPLE["layout"]())
    raw = EXAMPLE["feedback"]().strip()
    write(text, raw + suffix)
    with pytest.raises(ValueError, match="feedback"):
        mf.inspect(mf.ORIGINAL, design, text, 14)
