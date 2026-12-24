# SPDX-License-Identifier: Apache-2.0
"""Exercise the dev4 launch, extraction audit, reconstruction and geometry rejection."""
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import check_dev4
import check_toolchain
from check_restore import write
import dev4
import macro_feedback as mf
import power
import restore

EXAMPLE = runpy.run_path(str(mf.ORIGINAL.parents[1] / "sw/tests/test_macro_supply.py"))


def test_production_config(tmp_path):
    chip = check_dev4.source(tmp_path)
    cli = [sys.executable, "-B", dev4.HERE / "dev4.py"]
    subprocess.run([*cli, "adapt", chip, "--evidence", tmp_path], check=True)
    config = dev4.load(chip / "src/config.json")
    assert config["ERROR_ON_ILLEGAL_OVERLAPS"] is False
    assert config["ERROR_ON_PDN_VIOLATIONS"] is config["RUN_IRDROP_REPORT"] is config["RUN_LVS"] is True
    merged = dict(config, CLOCK_PERIOD=20.833333)
    write(tmp_path/"config.json", merged)
    subprocess.run([*cli, "config", tmp_path/"config.json"], check=True)
    with pytest.raises(ValueError, match="overlap"):
        dev4.validate(dict(merged, ERROR_ON_ILLEGAL_OVERLAPS=True), classify=True)
    # Disabling the stop with no replacement remains forbidden.
    with pytest.raises(ValueError, match="overlap"):
        dev4.validate(merged)


@pytest.mark.parametrize("fault,reason", [
    ({"text": "Illegal overlap between metal3 and metal4 (types do not connect)"}, "another kind"),
    ({"entries": [(90000, 90400)]}, "outside every macro"),
    ({"entries": [(4000, 4400)]}, "not inside one supply stripe"),
    ({"band": (40000, 41000)}, "on a real shape"),
])
def test_one_bad_among_good(tmp_path, fault, reason):
    design, text = tmp_path/"chip.def", tmp_path/"feedback.txt"
    write(design, EXAMPLE["layout"]())
    raw = EXAMPLE["feedback"]() + EXAMPLE["feedback"](**fault)
    write(text, raw)
    with pytest.raises(ValueError, match=reason):
        mf.inspect(mf.ORIGINAL, design, text, raw.count("feedback add"))


def test_exact_metal_boundary(tmp_path):
    design, text = tmp_path/"chip.def", tmp_path/"feedback.txt"
    write(design, EXAMPLE["layout"]())
    def check(y):
        write(text, EXAMPLE["feedback"](entries=[(1600, 1800)], band=(y, 59600)))
        return mf.inspect(mf.ORIGINAL, design, text, 1)
    assert check(58956)["entries"] == 1
    with pytest.raises(ValueError, match="real (metal|shape)"):
        check(58955)


def trial(root, count=14):
    """Extend the original synthetic archive with a real macro map and a small DEF."""
    args = check_toolchain.archive(root)
    work, reports, physical, _, _ = args
    old = reports / "evidence"
    chip = work / "chip"
    sim = root / "simulated"
    staged = chip / "verif/layout"
    staged.mkdir(parents=True)
    for name in ("macro_supply.py", mf.MAP):
        shutil.copyfile(mf.ORIGINAL / name, staged / name)
    (sim / "chip/verif").symlink_to(chip / "verif")
    design = physical / "def/sample.def"
    write(design, EXAMPLE["layout"]())
    (old / "final/def").mkdir()
    shutil.copyfile(design, old / "final/def/sample.def")
    feedback = old / "65-magic-spiceextraction/feedback.txt"
    write(feedback, EXAMPLE["feedback"]() if count else "")
    write(feedback.with_name("cif_scale.txt"), "0.005\n")
    write(old / "overlaps.log", f"{count} overlap entries, on {9 if count else 0} stretches "
          "of supply stripe over a macro's blockage where its layout is empty\n")
    write(old / "collection.json", dict(dev4.load(old / "collection.json"), overlaps=0))
    for conf in (chip/"src/config.json", chip/"src/config_merged.json", old/"config_merged.json",
                 work/"evidence/config_merged.json", old/"resolved.json"):
        cfg = dev4.load(conf)
        cfg["ERROR_ON_ILLEGAL_OVERLAPS"] = False
        if conf.name == "resolved.json":
            cfg.update(RUN_ANTENNA_REPAIR=True, ERROR_ON_TR_DRC=True, RUN_MAGIC_DRC=True)
        write(conf, cfg)
    files = "".join(f"{dev4.digest(p)}  src/{p.name}\n" for pat in ("*.v", "*.vh", "config*.json")
                    for p in sorted((chip/"src").glob(pat)))
    for folder in (old, work / "evidence"):
        write(folder/"source.sha256", files)
        write(folder/"flow-inputs.json", dev4.fingerprint(chip))
    for tag in ("65-magic-spiceextraction", "66-checker-illegaloverlap"):
        path = old / tag / "state_out.json"
        state = dev4.load(path)
        state["metrics"][mf.METRIC] = count
        write(path, state)
    final = old/"final/metrics.json"
    antenna = {"antenna__violating__nets": 0, "antenna__violating__pins": 0}
    write(old/"52-openroad-checkantennas-1/state_out.json", dict(metrics=antenna))
    write(final, {**dev4.load(final), **antenna, mf.METRIC: count})
    hashes = dev4.load(old/"final-hashes.json")
    hashes["final/def/sample.def"] = dev4.digest(design)
    hashes["final/metrics.json"] = dev4.digest(final)
    write(old/"final-hashes.json", hashes)
    write(old/"timed-hashes.json", dict(dev4.load(old/"timed-hashes.json"), **{"def": dev4.digest(design)}))
    write(old/"measure.json", {**dev4.load(old/"measure.json"), "def_sha256": dev4.digest(design),
                               mf.METRIC: count})
    write(old/"power.json", power.check(sim, classify=True))
    return args


@pytest.mark.parametrize("count", [14, 0])
def test_archive(tmp_path, count):
    args = trial(tmp_path, count)
    row = restore.restore(*args)
    review = row["power"]["overlap_review"]
    assert review["entries"] == row["timing"][mf.METRIC] == count
    assert review["stretches"] == (9 if count else 0)
    assert review["def_sha256"] == row["verified_sha256"]["def"]
    dev4.verify(args[0], require_feedback=True)


@pytest.mark.parametrize("fault", ["metric", "scale", "def", "summary", "spliced", "truncated",
                                   "unread", "antenna", "status", "stop"])
def test_reject_changed_evidence(tmp_path, fault):
    args = trial(tmp_path)
    old = args[1]/"evidence"
    step = old/"65-magic-spiceextraction"
    if fault == "metric":
        filename = step/"state_out.json"
        state = dev4.load(filename)
        state["metrics"][mf.METRIC] = 0
        write(filename, state)
    if fault == "scale":
        write(step/"cif_scale.txt", "0.05")
    if fault == "def":
        filename = step/"state_in.json"
        write(filename, {**dev4.load(filename), "def": "other.def"})
    if fault == "summary":
        with (old/"overlaps.log").open("a") as f:
            f.write("FAIL: more entries\n")
    if fault == "spliced":
        data = (step/"feedback.txt").read_text()
        write(step/"feedback.txt", data + "\n")
    if fault == "truncated":
        write(step/"feedback.txt", "")
    if fault == "unread":
        with (step/"feedback.txt").open("a") as f:
            f.write("feedback add damaged\n")
    if fault == "antenna":
        write(old/"52-openroad-checkantennas-1/state_out.json",
              {"metrics": {"antenna__violating__nets": 1, "antenna__violating__pins": 0}})
    if fault == "status":
        write(old/"collection.json", dict(dev4.load(old/"collection.json"), overlaps=1))
    if fault == "stop":
        write(old/"resolved.json", dict(dev4.load(old/"resolved.json"), ERROR_ON_ILLEGAL_OVERLAPS=True))
    with pytest.raises(ValueError):
        restore.restore(*args)
    assert not (args[0]/"evidence/verified.json").exists()
