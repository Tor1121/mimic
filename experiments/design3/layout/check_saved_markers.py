# SPDX-License-Identifier: Apache-2.0
"""Test collecting periodic reports without changing the router or its files."""
from hashlib import sha256
import io
import json
import tarfile

import pytest

from routing import save_markers as sm


def probe(root, d="tmp7__"):
    return root/f"47-project-repairrouting/{d}/runs/wokwi/01-openroad-detailedrouting"


def write(p, data=b"example"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def read(root):
    f = io.BytesIO()
    result = sm.save(root, f)
    f.seek(0)
    with tarfile.open(fileobj=f, mode="r:gz") as t:
        assert json.load(t.extractfile("index.json")) == result
        assert set(t.getnames()) == set(result) | {"index.json"}
        for key, item in result.items():
            data = t.extractfile(key).read()
            assert data == (root/item["source"]).read_bytes()
            assert item["size"] == len(data)
            assert item["sha256"] == sha256(data).hexdigest()
    return result


def test_both_passes_and_more_than_one_antenna_round(tmp_path):
    for path in (probe(tmp_path), tmp_path/"48-openroad-detailedrouting"):
        for sub in ["drt-run-0", "drt-run-1"]:
            for n in [5,10,15]:
                write(path/sub/f"chip.drc-{n}.rpt", f"{path} {sub} {n}\n".encode())
            for other in ("chip.drc", "chip.drc.xml", "custom.log", "chip.drc-1.rpt.log", "chip.odb"):
                write(path/sub/other)
    before = sorted(tmp_path.rglob("*"))
    result = read(tmp_path)
    assert sorted(tmp_path.rglob("*")) == before
    assert len(result) == 12
    assert result["probe/drt-run-0/chip.drc-10.rpt"]["iteration"] == 10
    assert result["outer/drt-run-1/chip.drc-5.rpt"]["iteration"] == 5


def test_nothing_left(tmp_path):
    assert read(tmp_path) == {}
    write(tmp_path/"48-other/drt-run-0/chip.drc-5.rpt")
    assert read(tmp_path) == {}


@pytest.mark.parametrize("kind", ["dir","file","duplicate"])
def test_alias_rejected(tmp_path, kind):
    root = probe(tmp_path)
    file = "drt-run-0/chip.drc-5.rpt"
    write(root/file)
    if kind == "dir":
        (root/"drt-run-1").symlink_to(root/"drt-run-0")
    elif kind == "file":
        (root/"drt-run-0/chip.drc-10.rpt").symlink_to(root/file)
    else:
        write(probe(tmp_path,"tmpother")/file)
    with pytest.raises(ValueError):
        read(tmp_path)
