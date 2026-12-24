# SPDX-License-Identifier: Apache-2.0
"""Predict exact USB and Ethernet pins with host retransmission handling."""
import argparse
from collections import Counter
from hashlib import sha256
from json import dumps
from pathlib import Path
import subprocess

from mimic import peers_usb as usb, regs
from bench import _response, _usb, FAULTS
from challenge import RECORD, stage, traffic
from timed_check import IDLE, WINDOW


FIRST = bytes.fromhex("7fc3ff018000a601")
SECOND = bytes([255] * 8)
THIRD = bytes.fromhex("a000b5c0ffe133ff")


def attempts(damage=False):
    # The peripheral misses ACK after both DATA0 and DATA1. Every retry
    # carries the same eight bytes as the previous accepted packet.
    yield "data0", "DATA0", FIRST, 8, None
    yield "again0", "DATA0", FIRST, 66, None
    yield "data1", "DATA1", SECOND, 66, None
    if damage:
        for fault in FAULTS:
            if fault != "toggle":
                yield fault, "DATA1", SECOND, 14, fault
        for bit in range(8):
            yield "pid_bit", "DATA1", SECOND, 14, bit
        yield "too_late", "DATA1", SECOND, 67, "late"
        yield "too_late", "DATA1", SECOND, 72, "late"
    yield "again1", "DATA1", SECOND, 8, None
    yield "data0", "DATA0", THIRD, 14, None


def prediction(index, attempt, overlap):
    label, pid, data, gap, fault = attempt
    duplicate = label.startswith("again")
    if isinstance(fault, int):
        packet = usb.data(pid, data)
        packet[fault] ^= 1
        answer = _usb(packet)
    else:
        answer = _response(data, pid, None if fault == "late" else fault)
    options = dict(gap=gap, repeat=True, duration=WINDOW, cadence="sof",
                   frame_number=(2046 + index) % 2048, ack_retry=True, early_grant=overlap)
    return answer, data if fault is None else None, duplicate, options


def run(simulator, damage=False, overlap=False, fair=False):
    trace = bytearray(stage("DATA0", True, "sof", 2046, ack_retry=True, early_grant=overlap, fair=fair))
    if fair:
        assert trace[2 * RECORD.size:] == stage("DATA0", True, "sof", 2046, ack_retry=True, early_grant=overlap)
    setup = len(trace) // RECORD.size
    trace.extend(IDLE * 47_648)
    totals = Counter()
    controls = {}
    simultaneous = []
    for i, attempt in enumerate(attempts(damage)):
        answer, report, again, options = prediction(i, attempt, overlap)
        if i == 1:
            controls["missing_ack"] = trace + traffic(answer, None, **options)
            controls["extra_frame"] = trace + traffic(answer, report, late=-int(overlap), **options)
        burst = traffic(answer, report, duplicate=again, **options)
        base = len(trace) // RECORD.size - setup + 1
        both = [base + t for t, oe in enumerate(burst[12::RECORD.size]) if oe == 60]
        if overlap and report is not None and not again:
            assert 62 <= len(both) <= 65 and both[-1] - both[0] == len(both) - 1
            simultaneous.append([both[0], both[-1] + 1])
        else:
            assert not both
        trace.extend(burst)
        trace.extend(IDLE * (48_000 - WINDOW))
        totals[attempt[0]] += 1
    if overlap and not damage:
        trace.extend(RECORD.pack(8, 0, 12, regs.INTR, 0xF0, 8, 0))
    clocks = len(trace) // RECORD.size
    result = subprocess.run([simulator], input=trace, stdout=subprocess.PIPE)
    assert result.returncode == 0 and result.stdout == f"{clocks} clocks identical\n".encode(), result.stdout
    caught = {}
    for name, stream in controls.items():
        result = subprocess.run([simulator], input=stream, stdout=subprocess.PIPE)
        assert result.returncode == 1 and b"enables" in result.stdout
        if name == "extra_frame":
            assert (b"(0x3c)" if overlap else b"(0x30)") in result.stdout, result.stdout
        caught[name] = result.stdout.decode().strip()
    print(dumps(dict(matched=totals, setup=setup, clocks=clocks, controls=caught, simultaneous=simultaneous,
                     fair=fair, ordinary_trace=sha256(trace[(2 if fair else 0)*RECORD.size:]).hexdigest(),
                     fresh_ack_gap=18 + int(overlap), retry_ack_gap=18,
                     trace=sha256(trace).hexdigest(), simulator=sha256(Path(simulator).read_bytes()).hexdigest()),
                indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("--damage", action="store_true")
    parser.add_argument("--overlap", action="store_true")
    parser.add_argument("--fair", action="store_true", help="enable and read back rotating page priority")
    run(**vars(parser.parse_args()))
