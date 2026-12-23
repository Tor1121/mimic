# SPDX-License-Identifier: Apache-2.0
"""Readback checks on synthetic archives, separate from layout acceptance."""
from zipfile import ZipFile

import pytest

from bundle import archive, digest, read, verify_clock


def test_readback(tmp_path):
    src, target = tmp_path / "input", tmp_path / "test.zip"
    src.write_bytes(bytes(range(256))*512)
    recorded = archive(target, {"route/view": src})
    assert read(target, digest(target)) == recorded
    with pytest.raises(ValueError, match="Different ZIP"):
        read(target, "0"*64)
    with pytest.raises(FileExistsError):
        archive(target, {"route/view": src})


@pytest.mark.parametrize("damage", ("policy", "archive", "corner", "sign", "log", "missing"))
def test_timing(damage):
    policy = {"CTS_APPLY_NDR": "none", "GRT_OVERFLOW_ITERS": 50}
    skew, hashes, metrics = {}, {}, {}
    resolved = dict(policy)
    data = dict(clock_rule=policy, initial_global_route={"settings": dict(policy)}, path_skew=skew)
    for i, corner in enumerate(("fast", "typ", "slow"), 1):
        reports = {name: str(i) for name in ("sta.log", "clock.rpt", "skew.min.rpt", "skew.max.rpt")}
        skew[corner] = dict(sha256=reports)
        for mode, value in (("setup", .1*i), ("hold", -.05*i)):
            metrics[f"clock__skew__worst_{mode}__corner:{corner}"] = value
            skew[corner][mode+"_ns"] = value
        for name in reports:
            hashes[f"route/57-openroad-stapostpnr/{corner}/{name}"] = reports[name]
    verify_clock(data, resolved, metrics, hashes)
    if damage == "policy":
        resolved["CTS_APPLY_NDR"] = "half"
    elif damage == "archive":
        data["initial_global_route"]["settings"]["GRT_OVERFLOW_ITERS"] = 5
    elif damage == "corner":
        del skew["slow"]
    elif damage == "sign":
        skew["typ"]["hold_ns"] *= -1
    elif damage == "log":
        hashes["route/57-openroad-stapostpnr/fast/sta.log"] = "changed"
    else:
        del skew["fast"]["sha256"]["skew.max.rpt"]
    with pytest.raises(ValueError):
        verify_clock(data, resolved, metrics, hashes)


@pytest.mark.parametrize("fault", ("extra", "missing", "repeat", "tamper", "unsafe"))
def test_bad_pack(tmp_path, fault):
    target = tmp_path / "bad.zip"
    name = "../bad" if fault == "unsafe" else "layout/view"
    with ZipFile(target, "x") as z:
        if fault != "missing":
            z.writestr(name, "data")
        if fault == "extra":
            z.writestr("extra", "data")
        z.writestr("SHA256SUMS", ("0"*64 + "  " + name + "\n") * (2 if fault == "repeat" else 1))
    with pytest.raises(ValueError):
        read(target, digest(target))
