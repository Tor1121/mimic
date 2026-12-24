# SPDX-License-Identifier: Apache-2.0
"""Exercise ACK recovery over a continuous clock and changing input data."""
import json

import pytest

from mimic import peers_usb as usb, regs
from retry import Retrying
from retry_trial import RetryTrial
from reverse_bench import Bench
from reverse_trial import DEFAULT, ReverseTrial


def exercise(driver, trials, *, format):
    bench = Bench(driver, format=format)
    sim = bench.sim
    results = []
    toggle, rejected = 0, False
    for trial in trials:
        assert trial.toggle == toggle
        n = len(bench.published)
        bench.run(trial)
        result = trial.check_wire()
        results.append((result["USB_PID"], result["USB_report_hex"], result.get("attempts", 0)))
        if not trial.valid:
            rejected = True
            assert len(bench.published) == n
        else:
            retries = len(getattr(trial, "failures", ()))
            assert [(pid, retry) for _, pid, retry in bench.published[n:]] == (
                [(toggle, False)] + [(toggle, True)] * retries)
            toggle ^= 1
        assert sim.model.core.irq == (toggle << 1) | (rejected << 7)
    clocks = bench.clocks
    status = bench.finish().status()
    assert status == dict(data1=bool(toggle), pending=False, retry=False, bad_frame_seen=rejected)
    assert not sim.bus.read(regs.FDEBUG) & 0x0fff0fff
    assert sim.host.tx_empty(1) and sim.host.tx_empty(2)
    assert sim.host.rx_empty(0) and sim.host.rx_empty(1)
    return dict(reports=results, status=status, clocks=clocks,
                setup=bench.setup, swaps=sim.model.swaps, publish=bench.published)


def run(sequence, *, format="udp_repeat"):
    def make_trials():
        toggle = 0
        for i, (report, failures) in enumerate(sequence):
            if failures is None:
                yield ReverseTrial(report, format=format, mode="fcs", toggle=toggle)
            else:
                yield RetryTrial(report, failures, toggle=toggle, format=format,
                                 distract=bool(failures), phase=i % 24)
                toggle ^= 1

    return exercise(Retrying, make_trials(), format=format)


@pytest.mark.parametrize("format", ["udp_repeat", "udp", "raw"])
def test_retries(format):
    sequence = [(DEFAULT, ("pid", "missing")), (bytes(8), None),
                (b"\xff"*8, ("late_j", "late")), (b"\x5a"*8, ())]
    print(json.dumps(run(sequence, format=format), sort_keys=True))


def test_all_ack_substitutions():
    pairs = usb.symbols(usb.handshake("ACK"))
    failures = [(i, pair) for i, p in enumerate(pairs)
                for pair in ((0, 0), (1, 1), (0, 1), (1, 0)) if pair != p]
    assert len(failures) == 57
    result = run([(DEFAULT, failures), (b"\x80"*8, ())])
    assert result["reports"][0][2] == 58
