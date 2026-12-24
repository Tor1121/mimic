# SPDX-License-Identifier: Apache-2.0
"""The extra hold step must check both build copies against the staged guide code."""
import json
import shutil
import subprocess

import pytest

import delay
import dev4
import grt_profile
from check_guide_api import prepare
from check_hold_inputs import trial


def inputs(folder, *, adapted=True, grouped=False):
    first, second, record, _ = trial(folder)
    staged = folder/"planner"
    staged.mkdir()
    original, _ = prepare(staged)
    record["power"]["overlap_review"] = {}
    for p in (first, second):
        index = p/"index"
        chip = p/"chip"
        meta = p/"evidence"
        for root in (index, chip):
            target = root/dev4.GUIDE
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original/dev4.GUIDE, target)
        subprocess.run(["git", "add", dev4.GUIDE], cwd=index, check=True)
        # Recreate both build copies with the actual dev4 overlap policy.
        cfg = chip/"src/config.json"
        cfg.write_bytes((index/"src/config.json").read_bytes())
        for k in dev4.FILES:
            (chip/k).write_bytes((index/k).read_bytes())
        dev4.adapt(chip, classify=True)
        (meta/"flow-inputs.json").write_text(json.dumps(dev4.fingerprint(chip)))
        if adapted:
            dev4.adapt_guides(chip, meta)
        raw = dict(dev4.load(cfg), CLOCK_PERIOD=20.833333, PL_TARGET_DENSITY_PCT=49,
                   VERILOG_FILES=["dir::mimic_store.v"],
                   FP_DEF_TEMPLATE="dir::../tt/tech/ihp-sg13cmos5l/def/tt_block_8x4_pgvdd.def")
        merged = chip/"src/config_merged.json"
        merged.write_text(json.dumps(raw))
        grt_profile.prepare(merged, "groups8" if grouped else "ndr-none")
        if grouped:
            (meta/"variant.txt").write_text("e1\n")
            dev4.add_groups(chip, meta)
        shutil.copyfile(merged, meta/"config_merged.json")
    revision, _ = delay.index(second/"index")
    assert delay.index(first/"index")[0] == revision
    return first, second, record, revision


@pytest.mark.parametrize("adapted,grouped", [(True,True), (True,False), (False,False)])
def test_checked_reconstruction(tmp_path, adapted, grouped):
    args = inputs(tmp_path, adapted=adapted, grouped=grouped)
    delay.sources(*args)
    for p in args[:2]:
        assert dev4.digest(p/"index"/dev4.GUIDE) == dev4.GUIDE_SOURCE
        expected = dev4.GUIDE_DEV4 if adapted else dev4.GUIDE_SOURCE
        assert dev4.digest(p/"chip"/dev4.GUIDE) == expected
        reserve = delay.stage.overlay(dev4.load(p/"chip/src/config_merged.json"))
        dev4.validate(reserve, resume=True, classify=True)
        assert grt_profile.identify(reserve) == ("groups8" if grouped else "ndr-none")


@pytest.mark.parametrize("bad", ["base", "work", "both", "index", "receipt", "mixed", "omit"])
def test_reject_different_planner(tmp_path, bad):
    first, second, record, revision = args = inputs(tmp_path, grouped=True)
    for p in (first, second):
        path = p/"chip"/dev4.GUIDE
        receipt = p/"evidence/flow-inputs.json"
        data = dev4.load(receipt)
        if bad == "both" or bad == ("base" if p == first else "work"):
            path.write_bytes(path.read_bytes()+b"\n")
            data[dev4.GUIDE] = dev4.digest(path)
        elif bad == "index":
            source = p/"index"/dev4.GUIDE
            source.write_bytes(source.read_bytes()+b"\n")
        elif bad == "receipt":
            data.pop(dev4.GUIDE)
        elif bad == "mixed" and p == second:
            path.write_bytes((p/"index"/dev4.GUIDE).read_bytes())
            data.pop(dev4.GUIDE)
        elif bad == "omit":
            for key in dev4.GROUP_FILES:
                (p/"chip"/key).unlink()
                data.pop(key)
        receipt.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="guide planner|staged flow|placement inputs"):
        delay.sources(*args)
