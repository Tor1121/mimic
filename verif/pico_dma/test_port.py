"""Check actual SPI edges, MISO data and device waveforms with Verilator."""

import subprocess
from itertools import pairwise
from pathlib import Path

import pytest
from mimic import regs as R

import vectors as v
from test_mimic import COST, bits, exercise
from traffic import FAST, Exchange, cost, paths, plans


def drive(tmp_path, job, phases):
    setup, msg, *rest = phases
    commands, checks = [], []
    tick = 16

    def hold(n, pads=0):
        nonlocal tick
        commands.append(f"0 {n} {pads}")
        tick += n

    def send(phase):
        nonlocal tick
        for t in phase:
            checks.append((tick + 14, t))
            commands.append(f"{t.lanes} {t.gap} {t.tx.hex()}")
            tick += 16 + 8 * t.clocks + t.gap * max(0, len(t.tx) - 2)

    hold(1, {"memory": 3, "can": 2, "ls": 2, "fs": 2, "ls24": 2}.get(job, 0))
    send(setup)
    start = tick
    spans = []
    if job in ("uart", "spi", "eth"):
        for t in msg:
            if t.tx[0] == R.sm_reg(0, R.SM_RXF):
                hold(433000 if msg[0].tx[0] == 128 | R.STORE_PTR else 520)
            send([t])
        hold({"uart": 482000, "spi": 20, "eth": 16600}[job])
    elif job in ("record", "capacity"):
        send(msg[:17])
        n = 1000 if job == "record" else 1024
        for i in range(n):
            hold(5, 65535 - i)
        hold(32, 65536 - n)
        send(msg[17:])
    elif job == "can":
        hold(1500, 2)
        for bit in v.can.frame(v.ID, v.CAN):
            hold(96, bit << 1)
        start = tick - 960
        send(msg)
    elif job == "ping":
        hold(500)
        for bit in bits(v.wire(v.PING)):
            hold(2, (1 - bit) << 6)
            hold(2, bit << 6)
        start = tick
        hold(12, 64)
        hold(3500)
        assert not msg
    elif job == "memory":
        assert not msg
        for pointer in (16, 17):
            for level in (3, 2):
                hold(240, level)
            for index, byte in enumerate([160, pointer, 161] + [255] * 4):
                if index == 2:
                    for level in (1, 3, 2):
                        hold(240, level)
                for k in [*reversed(range(8)), -1]:
                    level = byte >> k & 1 if k >= 0 else int(index < 3 or index == 6)
                    hold(240, level)
                    if index >= 3 and k >= 0:
                        spans.append((tick + 120, ((pointer + index - 3) ^ 0xB5) >> k & 1))
                    if index < 3 and k < 0:
                        spans.append((tick + 120, 0))
                    hold(240, level | 2)
            for level in (0, 2, 3):
                hold(240, level)
    else:
        div = {"ls": 32, "ls24": 16, "fs": 4}[job]
        images = dict(v.images())
        for i, phase in enumerate([msg, *rest]):
            for pair in [2] * 12 + images["setup"] + [2] * 8 + images[f"data{i}"]:
                hold(div, pair)
            spans.append(tick - div)
            hold(div * 40, 2)
            send(phase)
    # An independent instrumentation read, outside the traffic being scored.
    send([Exchange(bytes([R.FDEBUG]) + bytes(4))])
    wave = tmp_path / "wave"
    reply = subprocess.run(
        [Path(__file__).parent / "obj_dir/Vport", wave],
        input="\n".join(commands) + "\n",
        capture_output=True,
        text=True,
        check=True,
    )
    for line, (t, tx) in zip(reply.stdout.splitlines(), checks, strict=True):
        when, data, edges = line.split()
        assert (int(when), int(edges)) == (t, tx.clocks)
        value = bytes.fromhex(data)[1:]
        if tx.expected is not None:
            assert value == tx.expected, (t, tx.tx[:5].hex(), value[:8].hex(), tx.expected[:8].hex())
    assert not int.from_bytes(value, "little") & 0x0F0F00, "FIFO fault"  # TXOVER, RXUNDER
    raw = wave.read_bytes()
    assert len(raw) == tick * 2
    out, oe = raw[::2], raw[1::2]
    if job == "uart":
        cursor = start
        for n, b in enumerate(v.FRAME):
            i = out.index(0, cursor)
            if n == 0:
                first = i
            assert all(oe[i : i + 480])
            assert list(out[i + 24 : i + 480 : 48]) == [0, *bits([b]), 1]
            cursor = i + 480
        assert 0 not in out[cursor:]
        return cursor - first
    if job == "spi":
        rising = [i for i in range(start, tick) if out[i] & 6 == 2 and not out[i - 1] & 2]
        assert [out[i] & 1 for i in rising] == [b >> k & 1 for b in v.FRAME for k in reversed(range(8))]
        assert all(b - a == (96 if k % 8 == 0 else 48) for k, (a, b) in enumerate(pairwise(rising), 1))
        assert all(not x & 4 for x in out[rising[0] : rising[-1] + 1])
    if job in ("eth", "ping"):
        frame = v.FRAME if job == "eth" else v.REPLY
        expected = bytes(
            x
            for b in bits(v.wire(frame))
            for x in (1 + b, 2 - b)
            for _ in range(1 if job == "eth" else 2)
        )
        i = next(i for i in range(start, tick) if oe[i] & 48 and out[i] & 48)
        got = bytes(x >> 4 & 3 for x in out[i : i + len(expected)])
        assert got == expected
    if job == "can":
        assert 96 <= oe.index(1, start) - start < 168 and oe[start + 168] & 1
    if job == "memory":
        assert all((1 - (oe[i] & 1)) == bit for i, bit in spans)
    if job in ("ls", "ls24", "fs"):
        ack = bytes(a for a in images["ack"] for _ in range(div))
        for pos in spans:
            i = next(i for i in range(pos, pos + 8 * div) if oe[i] & 1 and out[i] & 3 == 1)
            assert bytes(x & 3 for x in out[i : i + len(ack)]) == ack


@pytest.mark.parametrize("job", COST)
def test_port(job, tmp_path):
    _, traces = exercise(job)
    for path in paths(job):
        phases = plans(job, traces, path)
        duration = drive(tmp_path, job, phases)
        setup, message = COST[job][:2] if path == "driver" else FAST[job][path]
        assert cost(phases[0]) == setup
        assert all(cost(phase) == message for phase in phases[1:])
        if job == "uart":
            assert duration == 480000
            if path in ("1", "4"):
                # Leave additional margin against overfilling TX.
                phases[1][0].gap += 16
                assert drive(tmp_path, job, phases) == 495984
                if path == "4":
                    # Same SCK count but no pacing. Lost bytes must be detected.
                    phases[1][0].gap = 0
                    with pytest.raises(AssertionError, match="FIFO fault"):
                        drive(tmp_path, job, phases)
        print(job, path, cost(phases[0]), cost(phases[1]), duration, flush=True)
