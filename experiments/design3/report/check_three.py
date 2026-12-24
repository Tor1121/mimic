# SPDX-License-Identifier: Apache-2.0
"""Use -p recorder to require agreement from all three RTL instances."""
from random import Random

import pytest

from three import transfer


def test_new_source_reports():
    rng = Random(48)
    rows = [transfer(lambda: rng.randbytes(8), phase=phase, ppm=ppm)
            for phase, ppm in ((0, 0), (7, -100), (23, 100))]
    assert len({tuple(row["setup_sha256"]) for row in rows}) == 1
    for key in ("source_hex", "usb_input_sha256", "td_plus_sha256", "ethernet_hex",
                "USB_output_sha256", "USB_report_hex"):
        assert len({row[key] for row in rows}) == len(rows)
    for row in rows:
        assert row["source_hex"] == row["USB_report_hex"]
        assert row["acknowledged"] and row["source_response"] == "DATA0"
        assert row["USB_replies"] == ["nak", "nak", "data", "nak"]


@pytest.mark.parametrize("fault", ["nak", "toggle", "disconnect"])
def test_three_negative(fault):
    row = transfer(lambda: bytes(8), fault=fault)
    assert row["source_writes"] == (0 if fault == "nak" else 9)
    assert (row["first_ack"] is not None) == (fault == "disconnect")
    assert (row["ethernet_hex"] is not None) == (fault == "disconnect")
    assert not row["acknowledged"] and row["USB_report_hex"] is None
    assert row["USB_replies"] == ["nak"] * 4


def test_three_with_sof():
    row = transfer(lambda: bytes([255] * 8), sof=True)
    assert row["frame"] == 2047
    assert row["source_hex"] == row["USB_report_hex"]
    assert row["acknowledged"] and row["source_response"] == "DATA0"
    assert row["USB_replies"] == ["nak", "nak", "data", "nak"]
