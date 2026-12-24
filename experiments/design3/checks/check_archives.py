# SPDX-License-Identifier: Apache-2.0
"""A valid hash still needs an unambiguous directory and unique evidence."""
from hashlib import sha256
from pathlib import Path
import stat
import sys
from zipfile import ZipFile, ZipInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archives


def fixture(root, name, member="raw/log", symlink=False):
    archive = root/(name+".zip")
    item = ZipInfo(member)
    if symlink:
        item.external_attr = stat.S_IFLNK << 16
    with ZipFile(archive, "w") as data:
        data.writestr(item, name)
    return dict(name=name, folder=name, id=len(name), run=777, head="a"*40,
                sha256=sha256(archive.read_bytes()).hexdigest(), bytes=archive.stat().st_size)


def test_exact(tmp_path):
    rows = [fixture(tmp_path, "one"), fixture(tmp_path, "four")]
    for i, select in enumerate(([], ["four"])):
        dest = tmp_path/str(i)
        archives.restore(rows, dest, select, tmp_path, False)
        assert (dest/"four/raw/log").read_text() == "four"
        assert (dest/"one/raw/log").exists() is (i == 0)
        with pytest.raises(ValueError, match="Destination exists"):
            archives.restore(rows, dest, select, tmp_path, False)


def test_retrieve(tmp_path, monkeypatch):
    row = fixture(tmp_path, "record")
    def gh(cmd, check, stdout):
        assert cmd == ["gh", "api", "repos/Tor1121/mimic/actions/artifacts/6/zip"]
        assert check
        stdout.write((tmp_path/"record.zip").read_bytes())
    monkeypatch.setattr(archives.subprocess, "run", gh)
    dest = tmp_path/"new"
    archives.restore([row], dest, [], tmp_path/"empty", True)
    assert (dest/"record/raw/log").read_bytes() == b"record"


@pytest.mark.parametrize("field,new", [
    ("run", 0), ("head", "b"*40), ("sha256", "0"*64), ("id", 3),
    ("name", "one"), ("name", ".."), ("folder", "../changed"), ("folder", "one/raw"),
    ("folder", "one"), ("bytes", 1)
])
def test_mismatch(tmp_path, field, new):
    rows = [fixture(tmp_path, "one"), fixture(tmp_path, "four")]
    rows[1][field] = new
    with pytest.raises(ValueError):
        archives.restore(rows, tmp_path/"new", [], tmp_path, False)
    assert not (tmp_path/"new").exists()


@pytest.mark.parametrize("member", ["foo/../file", "/", "/xyz", "foo\\file", "x:y", "./x", "z//x"])
def test_invalid(tmp_path, member):
    row = fixture(tmp_path, "one", member)
    with pytest.raises(ValueError, match="Invalid member"):
        archives.restore([row], tmp_path/"new", [], tmp_path, False)


def test_symlink(tmp_path):
    row = fixture(tmp_path, "one", symlink=True)
    with pytest.raises(ValueError, match="Unexpected symlink"):
        archives.restore([row], tmp_path/"new", [], tmp_path, False)
