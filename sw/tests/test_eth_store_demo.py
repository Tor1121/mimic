"""The Pico scripts on a modelled 10BASE-T cable, including the reply pins."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

from eth_10base_t import frame
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import Host
from mimic.sim import Sim
from test_eth_ping import PC_IP, PC_MAC, arp_request, echo_request, eth_ping, ipv4, sum16
from test_ethernet_rx import bursts, frame_in, pair
from test_ethernet_store_rx import Line
from util import EXAMPLES

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import eth_dump        # noqa: E402
import eth_store_demo  # noqa: E402


def test_pico_receiver_matches_source():
    assert eth_store_demo.RX == assemble((EXAMPLES / "ethernet_store_rx.pio").read_text())["ethernet_store_rx"]


def session(script, frames, traffic=None):
    """Send the next frame only when the host asks for it. Use the plain
    Host of pico_fpga even though Sim has a store-aware host of its own."""
    line = Line()
    sim = Sim(spi=traffic is not None, pads=line.sample, mid=line.sample)
    if traffic is not None:
        xfer = sim.bus.xfer

        def record(tx):
            rx = xfer(tx)
            traffic.append([tx.hex(), rx.hex()])
            return rx
        sim.bus.xfer = record

    lines = []
    todo = iter(frames)

    def wait():
        raw, cut = next(todo)
        sim.run(line.send(raw, cut=cut))

    assert script.run(Host(sim.bus), log=lines.append, count=len(frames), wait=wait, pulse_log2=12)
    if traffic is not None:
        sim.bus.xfer = xfer
    assert len(lines) == len(frames)
    assert sim.bus.read(R.CTRL) & 15 == 0
    assert sim.bus.read(R.STREAM_RX) == sim.bus.read(R.STREAM_TX) == 0
    wire = []
    pulses = 0
    for _, burst in bursts(pair(sim)):
        if burst == [(1, 0)] * 4:
            pulses += 1
            continue
        raw = frame_in(burst)
        assert raw[:8] == b"\x55" * 7 + b"\xd5"
        assert raw[8:] == frame(raw[8:-4])       # independent CRC over the transmitted bytes
        wire.append(raw[8:-4])
    assert pulses
    return lines, wire


ARP = frame(arp_request(eth_ping.IP))
PINGS = [frame(echo_request(i, n - 46)) for i, n in enumerate((64, 65, 600, 1518))]
FULL = PINGS[-1]
BAD = FULL[:-1] + bytes([FULL[-1] ^ 1])        # still a perfectly good IP and ICMP packet
FLIPPED = PINGS[1][:50] + bytes([PINGS[1][50] ^ 1]) + PINGS[1][51:]
RUNT = frame(ARP[:-5])                       # correct CRC, one byte below the minimum
OTHER = frame(ipv4(17, bytes(32)))
FRAMES = [(ARP, None), (PINGS[0], None), (BAD, None), (PINGS[1], None),
          (FULL, 63 * 8 + 3), (PINGS[2], None), (FULL + b"\0", 1518 * 8 + 1),
          (FULL, None), (FULL, 9 * 8), (FLIPPED, None), (RUNT, None), (OTHER, None)]


def test_dump_prints_exactly_one_verdict_per_frame():
    lines, wire = session(eth_dump, FRAMES)
    assert wire == []
    ping = "3c:22:fb:11:22:33 -> 02:00:4d:69:6d:63 0800 "
    assert lines == [
        "64 3c:22:fb:11:22:33 -> ff:ff:ff:ff:ff:ff 0806 good",
        "64 " + ping + "good",
        "1518 " + ping + "bad CRC",
        "65 " + ping + "good",
        "63 " + ping + "cut short",
        "600 " + ping + "good",
        ">1518 " + ping + "too long for this script",
        "1518 " + ping + "good",
        "9 - -> 02:00:4d:69:6d:63 - cut short",
        "65 " + ping + "bad CRC",
        "63 3c:22:fb:11:22:33 -> ff:ff:ff:ff:ff:ff 0806 cut short",
        "70 " + ping + "good",
    ]


def test_answers_only_good_requests_and_preserves_the_entire_ping():
    lines, wire = session(eth_store_demo, FRAMES)
    assert lines == [
        "64 good answered ARP", "64 good answered ping", "1518 bad CRC",
        "65 good answered ping", "63 cut short", "600 good answered ping",
        ">1518 too long for this script", "1518 good answered ping", "9 cut short",
        "65 bad CRC", "63 cut short", "70 good",
    ]
    assert len(wire) == 1 + len(PINGS)
    assert wire[0] == (PC_MAC + eth_ping.MAC + bytes.fromhex("0806 0001 0800 0604 0002")
                       + eth_ping.MAC + eth_ping.IP + PC_MAC + PC_IP + bytes(18))
    for request, reply in zip(PINGS, wire[1:]):
        assert len(reply) == len(request) - 4
        assert reply[:14] == PC_MAC + eth_ping.MAC + b"\x08\x00"
        assert reply[14:26] == request[14:26] and reply[26:34] == eth_ping.IP + PC_IP
        assert sum16(reply[14:34]) == 0 and sum16(reply[34:]) == 0
        assert reply[34:36] == b"\0\0" and reply[38:] == request[38:-4]


@pytest.mark.parametrize("script", [eth_dump, eth_store_demo])
@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_same_spi_bytes_and_lines_under_micropython(script, tmp_path):
    traffic = []
    lines, _ = session(script, [(PINGS[1], None)], traffic)
    path = tmp_path / "traffic.json"
    path.write_text(json.dumps(traffic))
    args = json.dumps({"count": 1, "pulse_log2": 12})
    run = subprocess.run(["micropython", str(SW / "tests" / "upy_replay.py"), str(path),
                          str(SW), script.__name__, args], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    assert run.stdout.splitlines() == lines + [f"MicroPython replay: {len(traffic)} transactions identical"]
