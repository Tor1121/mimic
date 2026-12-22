# SPDX-License-Identifier: Apache-2.0
"""Exercise the two timing readers together using small independent test records."""
import json
from pathlib import Path
import sys

import pytest

from check_timing_view import audit, write
import timed_receipt as reader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "timed"))
from check_dev4_binding import dev4_fixture  # noqa: E402


def result_files(d, result):
    for name in ("result.json", "sim.log", "audit.log"):
        write(d / name, result)


def records(d, corner, **kwargs):
    result = audit(d, corner)
    args = dev4_fixture(d, corner=corner, **kwargs)
    # The compact simulator stub replaces only keys in common. Keep full
    # audit data and update the exact warning totals for this circuit.
    more = reader.load(d / "result.json")
    assert more.pop("timing")["corner"] == corner
    result.update(more)
    audit_count = result["state"] + result["clock_gates"]
    result["timing"]["ignored_check_blocks"] = audit_count
    result["macro"]["warnings"] = audit_count + result["timing"]["ignored_conditions"]
    result_files(d, result)
    early = reader.binding.check(**args, timing_only=True)
    late = reader.binding.check(**args)
    assert early["manifest_checked"] and late["models_checked"]
    return result


@pytest.mark.parametrize("variant", ["c2", "e1"])
@pytest.mark.parametrize("repeat", [True, False])
def test_dev4_pair(tmp_path, variant, repeat):
    dirs = [tmp_path / c for c in ("slow", "fast")]
    for d in dirs:
        records(d, d.name, variant=variant, repeat=repeat, resumed=repeat)
    pair = reader.pair(*dirs)
    for row in pair.values():
        assert row["exact_file"] is (not repeat)
        assert row["state"] == reader.COUNT[variant]


@pytest.mark.parametrize("fault", ["missing-model", "substitute-model", "remove-toolchain",
                                   "wrong-tree", "lost-grid", "stale-route", "mixed-density"])
def test_changed(tmp_path, fault):
    dirs = [tmp_path / c for c in ("slow", "fast")]
    for d in dirs:
        obj = records(d, d.name)
        ref = reader.load(d / "verified.json")
        if fault == "missing-model":
            obj["models"].clear()
        if fault == "substitute-model":
            obj["models"]["sg13cmos5l_stdcell.v"] = "0" * 64
        if fault == "remove-toolchain":
            del ref["toolchain"]
        if fault == "wrong-tree":
            ref["staged_tree"] = "1" * 40
        if fault == "lost-grid":
            ref["reported_checks"]["power"] = 1
        if fault == "stale-route":
            ref["power"]["grid"]["sdc_sha256"] = "0" * 64
        if fault == "mixed-density" and d.name == "fast":
            ref["initial"] = 49
            record = reader.load(d / "timing.json")
            write(d / "timing.json", dict(record, initial=49))
        write(d / "verified.json", ref)
        result_files(d, obj)
    with pytest.raises(ValueError):
        reader.pair(*dirs)
