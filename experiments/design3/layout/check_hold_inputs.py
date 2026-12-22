# SPDX-License-Identifier: Apache-2.0
"""Exercise the actual adaptation while preparing a second trial. No physical tool calls."""
import json
import shutil
import subprocess

import pytest

import delay
import dev4


def trial(tmp_path):
    first, second = tmp_path/"first", tmp_path/"second"
    index = first/"index"
    root = dev4.HERE.parents[2]
    subprocess.run(["git", "init", "-q", "-b", "fixture", index], check=True)
    for key in (*dev4.FILES, *dev4.UNCHANGED, "src/config.json", "src/mimic_store.v",
                "librelane_plugin_route.py", "src/librelane_plugin_mimic_repair.py"):
        (index/key).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root/key, index/key)
    subprocess.run(["git", "add", "."], cwd=index, check=True)
    shutil.copytree(index, first/"chip", ignore=shutil.ignore_patterns(".git"))
    meta = first/"evidence"
    meta.mkdir()
    dev4.adapt(first/"chip", meta)
    cfg = dict(dev4.load(first/"chip/src/config.json"), CLOCK_PERIOD=20.833333)
    dev4.dump(meta/"config_merged.json", cfg)
    shutil.copyfile(meta/"config_merged.json", first/"chip/src/config_merged.json")
    revision, _ = delay.index(index)
    shutil.copytree(first, second)
    assert delay.index(second/"index")[0] == revision
    record = dict(toolchain=dev4.identify(), reported_checks={"power": 0}, power={"resumed": False})
    return first, second, record, revision


def test_unmodified_hardware_and_exact_adaptation(tmp_path):
    first, second, record, revision = trial(tmp_path)
    delay.sources(first, second, record, revision)
    expected = delay.adapted(second/"index")
    assert {k for k in expected if expected[k] != (second/"index"/k).read_bytes()} == {
        *dev4.FILES, "src/config.json"}
    assert dev4.load(second/"index/src/config.json")["meta"]["substituting_steps"] == dev4.OLD


@pytest.mark.parametrize("name", [*dev4.FILES, "src/mimic_store.v", "src/config.json",
                                  "src/config_merged.json", "librelane_plugin_route.py"])
def test_both_copies_cannot_authorize_the_same_change(tmp_path, name):
    args = trial(tmp_path)
    for work in args[:2]:
        with (work/"chip"/name).open("a") as f:
            f.write("\n")
        # Even two matching, freshly recalculated receipts cannot replace the index.
        path = work/"evidence/flow-inputs.json"
        receipt = dev4.load(path)
        if name in receipt:
            receipt[name] = dev4.digest(work/"chip"/name)
        path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match=name):
        delay.sources(*args)


@pytest.mark.parametrize("issue", ["version", "absent", "changed", "failed", "second-pass"])
def test_hold_requires_ordinary_dev4_source(tmp_path, issue):
    first, second, record, revision = trial(tmp_path)
    if issue == "version":
        record["toolchain"]["version"] = "3.1.0rc1"
    if issue == "absent":
        (first/"evidence/toolchain.json").unlink()
    if issue == "changed":
        (second/"evidence/flow-inputs.json").write_text("{}")
    if issue == "failed":
        record["reported_checks"]["power"] = 1
    if issue == "second-pass":
        record["power"]["resumed"] = True
    with pytest.raises(ValueError, match="toolchain|profiles|flow|ordinary"):
        delay.sources(first, second, record, revision)
