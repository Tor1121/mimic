# SPDX-License-Identifier: Apache-2.0
"""Sealed Verilog replay checks both sides including every half-clock input."""
from random import Random
from pathlib import Path
import shutil
import subprocess

import pytest

from direct import transfer
from receive_udp import receiver


def test_assembly(tmp_path):
    path = Path(__file__).with_name("take_udp.pio")
    output = tmp_path / "receiver.hex"
    import os
    cmd = os.environ.get("PIOASM") or shutil.which("pioasm")
    if not cmd:
        pytest.fail("pioasm required to check the new page")
    subprocess.run([cmd, "-o", "hex", path, output], check=True)
    assert [int(line, 16) for line in output.read_text().splitlines()] == receiver().instructions
    assert [i for i, (a, b) in enumerate(zip(receiver().instructions, receiver("udp_repeat").instructions))
            if a != b] == [receiver().public["header"]]


@pytest.mark.parametrize("phase", range(24))
def test_phases(phase):
    rng = Random(0x4830 + phase)
    r = transfer(lambda: rng.randbytes(8), phase=phase, ppm=[0, 100, -100][phase % 3])
    assert r["source_hex"] == r["USB_report_hex"]
    assert r["acknowledged"]
    assert 68 <= r["overlap_clocks"] <= 72, r
    assert r["USB_replies"] == ["nak", "nak", "data", "nak"]


def test_common_setup():
    results = [transfer(lambda: bytes([value]) * 8) for value in [0, 1, 127, 255]]
    assert len({r["setup_sha256"] for r in results}) == 1
    for key in ("wire_sha256", "USB_output_sha256", "tx_frame_hex", "USB_report_hex"):
        assert len({r[key] for r in results}) == len(results), key


@pytest.mark.parametrize("fault", ["usb", "wire", "disconnect"])
def test_rejection(fault):
    r = transfer(lambda: bytes.fromhex("7fc3ff018000a601"), fault=fault)
    assert (r["tx_frame_hex"] is None) == (fault == "usb")
    assert not r["acknowledged"] and r["USB_report_hex"] is None
    assert r["rejected"] == (fault == "wire")
    assert r["USB_replies"] == ["nak"] * 4
