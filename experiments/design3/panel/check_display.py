# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
import subprocess

import pytest

from display import one
from matrix import PROGRAMS

TILE = bytes.fromhex("7fc3ff018000a601")


def test_assembly():
    src = Path(__file__).with_name("panel.pio")
    reference = json.loads(subprocess.check_output([os.environ["PIOASM"], "-o", "json", src]))
    assert list(PROGRAMS) == [row["name"] for row in reference["programs"]]
    for name, ref in zip(PROGRAMS, reference["programs"], strict=True):
        p = PROGRAMS[name]
        assert 0 < len(p.instructions) <= 32
        assert p.instructions == [int(i["hex"],16) for i in ref["instructions"]]
        assert (p.wrap_target, p.wrap, p.public) == (ref["wrapTarget"], ref["wrap"], ref["publicLabels"])


def test_live():
    result = one(lambda: TILE)
    print({k:v for k,v in result.items() if k != "scans"})
    assert result["columns"] == 2048
    assert result["differences"] == 0


@pytest.mark.parametrize("mode", ["control", "inline", "sticky", "selector"])
def test_required(mode):
    result = one(lambda: TILE, mode)
    print(mode, result["read"], result["differences"])
    assert result["differences"] > 0


@pytest.mark.parametrize("fault", ["usb", "wire", "cut"])
def test_no_bad_update(fault):
    assert one(lambda: TILE, fault=fault)["read"] == bytes(8).hex()


def test_changed_after_setup():
    tiles = [bytes(8), b"\xff"*8, bytes.fromhex("182442a581423c00"), bytes.fromhex("81c3e7ff7e3c1800")]
    trials = [one(lambda: tile, phase=phase, ppm=ppm)
              for tile, phase, ppm in zip(tiles, (0, 7, 13, 23), (0, 100, -100, 0))]
    assert len({t["setup_sha256"] for t in trials}) == 1
    assert len({t["sha256"] for t in trials}) == len(tiles)


def test_series():
    from stream import run, FIRST, DISCARDED, LAST
    result = run(lambda: [bytes.fromhex(value) for value in (FIRST, DISCARDED, LAST)],
                 capture=os.environ.get("PANEL_CAPTURE"))
    print({k:v for k,v in result.items() if k != "scans"})
    assert len(result["scans"]) == 30
