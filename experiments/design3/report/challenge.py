"""Drive and predict a whole transaction without stepping the chip model.

Only setup uses the driver and model. Every clock after arming comes from
a separate description of host activity, expected pad levels and enables.
The RTL simulator checks all those clocks, including disabled pads.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from struct import Struct
import subprocess
import sys
from zlib import crc32

from mimic import peers_usb as usb
from mimic.sim import Sim

from bench import _drive, _usb, decode, sof_token
from relay import prepare
from repeat import arm

RECORD = Struct("<HHBBIHBxxx")
ACTIVE = 4032


def setup(load):
    board = Sim(pads=lambda: 8)
    stream = bytearray()
    step = board.model.step

    def record(pads=0, bus=None, mid=None):
        answer = step(pads, bus, mid)
        assert mid is None
        flags, addr, data = 0, 0, 0
        if bus:
            addr = bus[1]
            if bus[0] == "w":
                flags, data = 2, bus[2]
            else:
                flags, data = 12, answer
        stream.extend(RECORD.pack(pads, 0, flags, addr, data, board.model.pads_out, board.model.pads_oe))
        return answer

    board.model.step = record
    load(board.host)
    return bytes(stream)


@lru_cache(None)
def stage(pid, repeat=False, cadence="request", first_frame=0, ack_retry=False, early_grant=False,
          fair=False):
    if repeat:
        assert pid == "DATA0"
        def configure(host):
            if fair:
                from mimic import regs
                host.page_fair()
                assert host.bus.read(regs.PAGE_ORDER) == 1
            arm(host, cadence=cadence, first_frame=first_frame, ack_retry=ack_retry, early_grant=early_grant)
        return setup(configure)
    assert not fair
    return setup(lambda host: prepare(host, pid=pid))


def frame(report, repeat=False):
    # Literal wire header, checked again by the receiving peer.
    data = bytes.fromhex("020000000002 020000000001 0800 4500002e000040004011b6bb "
                         "c0000201 c0000202 b798bb80001a0795 0108")
    if repeat:
        data = bytes.fromhex("020000000002 020000000001 0800 45000036000040004011b6b3 "
                             "c0000201 c0000202 b798bb8000221ef0 0108 4d494d4943010b01")
    for word in report[:4], report[4:]:
        data += word + bytes(b ^ 255 for b in word)
    return (bytes([85] * 7 + [213]) + data + crc32(data).to_bytes(4, "little"))


def waveform(raw, repeat=False):
    halves = []
    for byte in raw:
        for k in range(8):
            bit = byte >> k & 1
            halves.extend([1 + bit, 2 - bit])
    if not repeat:
        halves.extend([1] * 6 + [0] * 2)
    levels = [0]
    for i, level in enumerate(halves):
        levels.extend([level] * (round((i + 1) * 12 / 5) - round(i * 12 / 5)))
    return levels + [1] * (14 if repeat else 0) + [0]


def traffic(answer, report, *, gap=14, ppm=0, phase=0, late=0, repeat=False,
            duration=ACTIVE, cadence="request", frame_number=None, ack_retry=False, duplicate=False,
            early_grant=False):
    assert not duplicate or (ack_retry and report is not None)
    assert not ack_retry or (repeat and cadence == "sof")
    assert not early_grant or ack_retry
    token = [2] * int(repeat) + _drive(usb.token("IN", 11, 1))
    token_start = 6
    if cadence == "sof":
        sof = [2] + _drive(sof_token(frame_number))
        # Both starts are relative to the timer. Only the idle gap
        # between the tokens depends on the number of stuffed bits.
        token_start = 335
        assert token_start + 2 - (12 + len(sof) - 4) >= 8
    start = token_start + len(token) - 4 + gap
    # Each transition is quantized independently at the sampling clock.
    external = bytearray()
    for i, symbol in enumerate(answer, 1):
        ticks = (4 * i * 1_000_000 + phase) // (1_000_000 + ppm)
        external.extend([symbol] * (ticks - len(external)))
    trace = bytearray(RECORD.size * duration)
    drive = bytearray([8] * (duration + 1))
    oe = bytearray(duration + 1)

    def output(when, symbols, base):
        for t, symbol in enumerate(symbols, when):
            drive[t] = (drive[t] & ~(3 << base)) | symbol << base
            oe[t] |= 3 << base

    if cadence == "sof":
        output(12, sof, 2)
    output(token_start, token, 2)
    if report is not None:
        # USB ACK starts 15 clocks after nominal J. The Ethernet flag
        # becomes visible on that clock. SM2 samples it at clocks 1 mod 3.
        ack = start + 4 * (len(answer) - 1) + 15 + late
        eth = ack + 4 + (1 - ack) % 3
        if repeat:
            # Reuse the transmitting machine as encoder after the ACK.
            ack += 2 + int(ack_retry) + int(early_grant and not duplicate)
            eth = ack + 207
            if cadence in ("periodic", "sof"):
                # IRQ 7 becomes visible 194 clocks after ACK K or
                # three clocks before it on an early grant. SM3 only
                # sees the grant request on clocks 3 modulo 4.
                ready = ack + (-3 if early_grant else 194)
                eth = ready + (3 - ready) % 4 + 14
        output(ack - 1, _drive(usb.handshake("ACK")), 2)
        if not duplicate:
            wave = waveform(frame(report, repeat), repeat)
            assert decode(wave, repeat) == report
            output(eth, wave, 4)
    assert start + len(external) <= duration
    for t in range(duration):
        pins = drive[t] & 12
        if 0 <= t - start < len(external):
            assert not oe[t] & 12
            pins = external[t - start] << 2
        RECORD.pack_into(trace, RECORD.size * t, pins | int(t < 4 and cadence == "request"),
                         0, 0, 0, 0, drive[t + 1], oe[t + 1])
    return trace


def cases(count):
    rng = Random(48)
    for i in range(count):
        report = rng.randbytes(8)
        pid = ("DATA0", "DATA1")[i % 2]
        yield "random", pid, _usb(usb.data(pid, report)), report, dict(gap=8 + i % 23)
    for data in (bytes(8), bytes([255] * 8), bytes.fromhex("7fc3ff018000a601")):
        pid = "DATA0"
        packet = usb.data(pid, data)
        levels = _usb(packet)
        for ppm in (-2000, 0, 2000):
            for phase in range(0, 1_000_000, 125_000):
                yield "offset", pid, levels, data, dict(ppm=ppm, phase=phase)
        for i in range(len(packet)):
            bad = packet.copy()
            bad[i] ^= 1
            yield "pid" if i < 8 else "payload" if i < 72 else "crc", pid, _usb(bad), None, {}
        for i in range(len(levels) - 3, len(levels)):
            for bad_state in set(range(4)) - {levels[i]}:
                bad = levels.copy()
                bad[i] = bad_state
                yield "eop", pid, bad, None, {}
        for i in range(len(levels) - 3):
            for kind, fault in (("se0", 0), ("se1", 3), ("symbol", levels[i] ^ 3)):
                bad = levels.copy()
                bad[i] = fault
                yield kind, pid, bad, None, {}
            if i >= 7 and len(set(levels[i-7:i])) == 1:
                bad = levels.copy()
                bad[i:-3] = [v ^ 3 for v in bad[i:-3]]
                yield "stuff", pid, bad, None, {}


def run(simulator, count):
    totals, failures = Counter(), Counter()
    clocks = 0
    digest = sha256()
    for i, (kind, pid, packet, expected, options) in enumerate(cases(count)):
        stream = stage(pid) + traffic(packet, expected, **options)
        n = len(stream) // RECORD.size
        r = subprocess.run([simulator], input=stream, stdout=subprocess.PIPE, check=False)
        if r.returncode or r.stdout != f"{n} clocks identical\n".encode():
            failures[kind] += 1
            if failures[kind] <= 3:
                print(i, kind, options, r.stdout.decode().strip(), file=sys.stderr, flush=True)
            continue
        totals[kind] += 1
        clocks += n
        digest.update(stream)
    data = bytes([255] * 8)
    wrong = stage("DATA0") + traffic(_usb(usb.data("DATA0", data)), data, late=1)
    control = subprocess.run([simulator], input=wrong, stdout=subprocess.PIPE, check=False)
    assert control.returncode == 1 and b"enables" in control.stdout
    print(json.dumps(dict(matched=totals, failed=failures, clocks=clocks, trace=digest.hexdigest(),
                          late_detected=control.stdout.decode().strip(),
                          simulator=sha256(Path(simulator).read_bytes()).hexdigest()), indent=2))
    assert not failures


if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 100)
