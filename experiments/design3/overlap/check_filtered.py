# SPDX-License-Identifier: Apache-2.0
"""Feed correct-FCS frames to the fixed-flow filter, then check recovery."""
import json
from random import Random

import pytest

from check_retry import exercise
from eth_10base_t import edges, frame
from mimic import peers_usb as usb
from filtered import Filtered
from filtered_trial import baseline, changed, group, reject, unrelated, validate
from reverse_trial import ReverseTrial
from traffic import HALF, PERIOD


@pytest.mark.parametrize("format", ["udp_repeat", "udp"])
def test_other_flows(format):
    result = exercise(Filtered, group(format), format=format)
    print(json.dumps(result, sort_keys=True))


@pytest.mark.parametrize("format", ["udp_repeat", "udp"])
def test_lengths(format):
    def trials():
        body = baseline(format)
        for size in (1, 4, 7, 8, 16, 21, len(body)-17, len(body)-16,
                     len(body)-13, len(body)-12, len(body)-8, len(body)-5,
                     len(body)-4, len(body)-3, len(body)-1):
            yield reject(body[:size])
        for extra in (1, 4, 8, 16):
            yield reject(body + bytes(extra))
        for mode in ("fcs", "minus_one", "plus_one"):
            yield ReverseTrial(mode=mode, format=format)
        yield ReverseTrial(format=format)
        yield ReverseTrial(b"\xff"*8, format=format, toggle=1)

    exercise(Filtered, trials(), format=format)


@pytest.mark.parametrize("format", ["udp_repeat", "udp"])
def test_every_byte(format):
    def trials():
        body = baseline(format)
        for i in range(len(body)):
            yield reject(changed(body, i, 1 << (i % 8)), phase=i % 24, ppm=100*(-1)**i)
        yield ReverseTrial(format=format)

    exercise(Filtered, trials(), format=format)


@pytest.mark.parametrize("format", ["udp_repeat", "udp"])
def test_changed_reports(format):
    def trials():
        rng = Random(721)
        for i in range(24):
            report = rng.randbytes(8) if i % 6 > 1 else b"\xff"*8
            trial = ReverseTrial(report, format=format, toggle=i%2, phase=i, ppm=100*(-1)**i,
                                 ack_gap=1 + i%6, usb_ppm=(-500, 0, 500)[i//8],
                                 usb_phase=(i-11.5)/24, usb_jitter=0.1)
            validate(trial.raw[:-4])
            yield trial

    result = exercise(Filtered, trials(), format=format)
    clocks = [t - 5900*i for i, (t, _, _) in enumerate(result["publish"])]
    assert len(clocks) == 24
    print(format, "first and last publication", min(clocks), max(clocks))


class DuringReject(ReverseTrial):
    """One poll during the damaged frame, then keep both USB lines idle."""
    reply_count = 1

    def script(self, h):
        yield from h.idle(4)
        yield from h.send(usb.token("IN", self.addr, self.ep))
        packet = yield from h.receive()
        assert packet == usb.handshake("NAK")
        self.responses.append(("nak", packet))
        yield from h.idle(6)


@pytest.mark.parametrize("format", ["udp_repeat", "udp"])
@pytest.mark.parametrize("ppm", [-100, 100])
def test_interpacket_gap(format, ppm):
    """After each rejection the next preamble starts at the 96-bit gap."""
    def trials():
        # First arm DATA1. No following rejection may advance the PID.
        yield ReverseTrial(format=format)
        body = baseline(format)
        bad_fcs = changed(frame(body), len(body))
        raw = [frame(other) for other in unrelated(body)]
        raw += [bad_fcs, frame(body[:3]), frame(body[:-11]), frame(body+b"\x00")]
        raw.append(ReverseTrial(b"\x55"*8, format=format).raw)
        bit = 100000 / (1 + ppm / 1e6)       # Ethernet bit time, ps
        phase = 0
        for i, packet in enumerate(raw):
            good = i == len(raw)-1
            kind = ReverseTrial if good else DuringReject
            trial = kind(b"\x55"*8, raw=packet, ppm=ppm, jitter=0,
                         mode="good" if good else "payload", toggle=1)
            # Keep one transmitter clock across trials. Move only the
            # boundary of each Python run to a nearby whole chip clock.
            trial.events = []
            for ns, level in edges(packet, start=504.7+phase/1000, ppm=ppm):
                ps = round(ns*1000)
                trial.events.append((ps + (ps % HALF == 0), level))
            if not good:
                phase += (64 + len(packet)*8 + 96) * bit
                trial.cycles = round(phase / PERIOD)
                phase -= trial.cycles * PERIOD
            yield trial

    result = exercise(Filtered, trials(), format=format)
    assert len(result["publish"]) == 2
    assert [t[1] for t in result["publish"]] == [0, 1]
