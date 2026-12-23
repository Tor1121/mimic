# SPDX-License-Identifier: Apache-2.0
"""Readback checks on synthetic archives, separate from layout acceptance."""
from zipfile import ZipFile

import pytest

from bundle import archive, digest, read


def test_readback(tmp_path):
    src, target = tmp_path / "input", tmp_path / "test.zip"
    src.write_bytes(bytes(range(256))*512)
    recorded = archive(target, {"route/view": src})
    assert read(target, digest(target)) == recorded
    with pytest.raises(ValueError, match="Different ZIP"):
        read(target, "0"*64)
    with pytest.raises(FileExistsError):
        archive(target, {"route/view": src})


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
