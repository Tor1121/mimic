# SPDX-License-Identifier: Apache-2.0
"""Ensure the optional trace shows the tested traffic on the real grid."""
import pytest

from demo import simultaneous, transfer
from reverse_trial import DEFAULT
from traffic import Case, HALF, PERIOD


@pytest.mark.parametrize("mode", ["overlap", "filtered", "checked"])
def test_waveform(tmp_path, mode):
    path = tmp_path / "trace.vcd"
    if mode == "overlap":
        record = simultaneous(Case().payload, path)
        expected = record["USB_enable"]
        assert record["concurrent_drive_clocks"] == 476
    else:
        record = transfer(DEFAULT, path, checked=mode == "checked")
        expected = [s for phase in record["phases"] for s in phase["USB_enable"]]
        assert [p["PID"] for p in record["phases"]] == ["DATA0", None, "DATA1"]
        assert len(record["published"]) == 3
    names = {}
    enable = []
    t = -1
    clocks = edges = 0
    for line in path.read_text().splitlines():
        if line.startswith("$var"):
            _, _, _, code, name, _ = line.split()
            names[code] = name
        elif line.startswith("#"):
            assert int(line[1:]) > t
            t = int(line[1:])
        elif line.startswith(("0", "1")):
            name = names[line[1:]]
            if name == "clk" and line[0] == "1":
                assert t == clocks * PERIOD + HALF
                clocks += 1
            if name == "usb_enable" and t:
                assert (t + HALF) % PERIOD == 0
                enable.append((t + HALF)//PERIOD)
            if name == "rx" and t:
                assert t % HALF
                edges += 1
    assert clocks == record["clocks"] and edges > 500
    assert t == clocks * PERIOD
    assert enable == [boundary for span in expected for boundary in span]
