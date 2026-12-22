# SPDX-License-Identifier: Apache-2.0
"""Decode the files a user opens and compare them with the displayed times."""
from contextlib import redirect_stdout
from io import StringIO
import re
from struct import unpack_from

from bench import _drive, receive
from mimic import peers_usb as usb
from show import demo


def read_pcap(path):
    data = path.read_bytes()
    assert unpack_from("<IHHIIII", data) == (0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    packets = []
    offset = 24
    while offset < len(data):
        sec, us, size, original = unpack_from("<IIII", data, offset)
        assert size == original and us < 1_000_000
        offset += 16
        packets.append((sec * 1_000_000 + us, data[offset:offset + size]))
        offset += size
    assert offset == len(data)
    return packets


def read_vcd(path):
    lines = path.read_text().splitlines()
    assert lines[0] == "$timescale 1ps $end"
    names, data, active = {}, {}, {}
    clock = 0
    for line in lines:
        if line.startswith("$var wire 1 "):
            _, _, _, ident, name, _ = line.split()
            names[ident] = name
            data[name] = bytearray()
        elif line.startswith("#"):
            ps = int(line[1:])
            tick = (3 * ps + 31_250) // 62_500
            assert abs(3 * ps - 62_500 * tick) <= 1
            assert tick >= clock
            for name, value in active.items():
                data[name].extend(bytes([value]) * (tick - clock))
            clock = tick
        elif line[0] in "01":
            active[names[line[1:]]] = int(line[0])
    assert all(len(signal) == clock for signal in data.values())
    assert data["dm_oe"] == data["dp_oe"] and data["tdp_oe"] == data["tdm_oe"]
    return data


def inspect(tmp_path, reports, recover=False):
    pcap, vcd = tmp_path / "reports.pcap", tmp_path / "reports.vcd"
    out = StringIO()
    with redirect_stdout(out):
        demo(reports, recover=recover, capture=pcap, waveform=vcd)
    text = out.getvalue()
    packets, signals = read_pcap(pcap), read_vcd(vcd)
    setup = int(re.search(r"after (\d+) setup clocks", text)[1])
    intervals = [(int(a), int(b)) for a, b in
                 re.findall(r"Ethernet enabled at (\d+), released at (\d+)", text)]
    good = [bytes.fromhex(s) for s in reports if s != "retry" and not s.startswith("bad-")]
    assert len(intervals) == len(good) == len(packets)
    assert sum(signals["tdp_oe"]) == sum(b-a for a, b in intervals)
    for (a, b), expected, (us, frame) in zip(intervals, good, packets):
        assert us == (a + 1 + 307) // 48
        levels = [signals["tdp"][t] | signals["tdm"][t] << 1 for t in range(setup+a, setup+b)]
        data, raw = receive(levels, repeat=recover)
        assert expected == data and raw[8:-4] == frame
        assert all(signals["tdp_oe"][setup+a:setup+b])
        assert signals["dm_oe"][setup+a]
    acks = [(int(a), int(b)) for a, b in re.findall(r"ACK at (\d+), USB released at (\d+)", text)]
    assert len(acks) == len(good) + reports.count("retry")
    for start, end in acks:
        waveform = [signals["dm"][t] | signals["dp"][t] << 1
                    for t in range(setup+start-1, setup+end)]
        assert waveform == _drive(usb.handshake("ACK"))
    if recover:
        assert not any(signals["request"])
        assert "Corrupt CRC" in text and "No second Ethernet frame" in text
        assert len(re.findall("  SOF ", text)) == len(reports)


def test_single_capture(tmp_path):
    inspect(tmp_path, ["7fc3ff018000a601"])


def test_recovery_capture(tmp_path):
    inspect(tmp_path, ["7fc3ff018000a601", "bad-retry", "retry", "abffffffffffffcd"], True)
