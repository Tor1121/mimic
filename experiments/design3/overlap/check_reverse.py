# SPDX-License-Identifier: Apache-2.0
"""Host silence, CRC error controls and live Ethernet to USB report tests."""
import json
from random import Random

import pytest

from reverse_bench import Bench
from reverse import Reverse
from reverse_trial import BAD_FRAME, DEFAULT, ReverseTrial


def run(report=DEFAULT, *, mode="good", addr=44, ep=1, toggle=0,
        phase=0, ppm=100, jitter=5.0):
    bench = Bench(Reverse, addr, ep, toggle)
    # Make the Ethernet payload only now. No script or lookup table
    # for it is given to the device.
    trial = ReverseTrial(report, mode=mode, addr=addr, ep=ep, toggle=toggle,
                         phase=phase, ppm=ppm, jitter=jitter)
    bench.run(trial)
    port = bench.finish()
    assert bench.sim.model.swaps == 2 * trial.valid
    assert len(bench.published) == int(trial.valid)
    result = trial.check(port)
    result.update(setup_sha256=bench.setup, publish=[t+1 for t, _, _ in bench.published])
    return result, trial.wire


def test_demo():
    result, _ = run()
    print(json.dumps(result, sort_keys=True))


def test_live():
    cases = [bytes(8), b"\x01" + bytes(7), b"\xff"*8, Random(412).randbytes(8)]
    trials = [run(report) for report in cases]
    assert len({r["setup_sha256"] for r, w in trials}) == 1
    assert len({r["USB_output_sha256"] for r, w in trials}) == len(cases)
    assert len({bytes(w[:3900]) for r, w in trials}) == 1


@pytest.mark.parametrize("mode", BAD_FRAME + ("none", "ack"))
def test_damage(mode):
    run(mode=mode)


@pytest.mark.parametrize("phase", range(24))
def test_phases(phase):
    addr, ep = [(44, 1), (127, 1), (125, 15)][phase % 3]
    report = Random(phase).randbytes(8) if phase % 4 else b"\xff"*8
    run(report, addr=addr, ep=ep, toggle=phase % 2, phase=phase, ppm=100*(-1)**phase)
