# SPDX-License-Identifier: Apache-2.0
"""Replay board workloads on the revision with direct instruction issue."""
from contextlib import redirect_stdout
from io import StringIO

import pytest
from mimic import regs as R

import check_board_scan as line
import check_edges as edges
import check_feedback as feedback
import check_force as force
import check_latency as timing
import check_pico
import check_status as status
import on_pico as P
import on_pico_latency as T

pytestmark = pytest.mark.skipif(not hasattr(R, "PIO_COMPAT_IMMEDIATE_LSB"),
                                reason="requires direct issue bit 5")


def direct_port(combined=False):
    port = check_pico.Model(compatibility=False)
    # Keep bit 2 off. Bit 5 must ignore direct delays on its own.
    port.sim.host.pio_compat(outputs=combined, mov=combined, pad_inputs=combined,
                             input_stage=combined, immediate=True)
    assert port.sim.bus.read(R.PIO_COMPAT) == (0x3b if combined else 0x20)
    return port


def test_interrupted_instructions():
    port, rows = direct_port(), []
    force.cases(port, lambda k, v: rows.append((k, v)))
    assert check_pico.compare(rows, force.predictions(True)) == {}
    assert len(check_pico.compare(rows, force.predictions())) == 21


def test_counter():
    port, rows = direct_port(), []

    def issue(reg, value, extra):
        port.sim.bus.write(port.addr[reg], value)
        port.sim.run(8 + extra)
        port.sim.bus.write(port.addr[T.CTRL], 0)

    T.measure(port, issue, lambda n, counts: rows.append(counts))
    assert timing.classify(rows) == 0
    assert rows[0] == [0, 8, 9, 8, 9]


def test_status():
    assert status.capture(direct_port()) == status.predictions()


def test_documented_stream():
    # RP2040 §3.5.7 pp. 342–344. Start in a hang loop, then force a
    # jump to the OUT EXEC loop. The second TX word is data for OUT X.
    port = direct_port()
    w, r = port.write, port.read
    P.fresh(port)
    P.program(port, (0, 0x60e0, 1))
    w(P.SHIFT0, 1 << 17)
    w(P.CTRL, 1)
    port.pause()
    assert r(P.PC0) == 0
    w(P.CMD0, 1)
    assert r(P.PC0) == 1
    for word in (0x6020, 12345678, 0x4020, 0x8020):
        w(P.TX0, word)
    port.pause()
    assert r(P.FLEVEL) & 255 == 0x10
    assert r(P.RX0) == 12345678
    assert r(P.FLEVEL) & 255 == 0
    assert r(P.PC0) == 1 and r(P.CMD0) == 0x60e0


def test_output_cases():
    port, rows = direct_port(True), []
    for group in (P.stopped, P.running, P.corners):
        group(port, lambda k, v: rows.append((k, v)))
    assert check_pico.compare(rows, check_pico.predictions()) == {}


def test_edge_cases():
    port, rows = direct_port(True), []
    for group in (edges.stopped, edges.races, edges.host_races, edges.side_delay):
        group(port, lambda k, v: rows.append((k, v)))
    assert check_pico.compare(rows, edges.predictions()) == {}


def test_feedback():
    port, rows = direct_port(True), []
    port.addr[0x38] = R.INPUT_SYNC_BYPASS
    port.sim.bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
    P.fresh(port)
    feedback.samples(port, lambda k, v: rows.append((k, v)), gpio=2)
    assert check_pico.compare(rows, feedback.predictions(2, 4)) == {}


@pytest.mark.parametrize("variant,sdk", ((0, False), (1, False), (0, True)))
def test_relocated_lines(variant, sdk):
    port = direct_port(True)

    class Memory:
        def __getitem__(self, addr):
            return port.read(addr - 0x50200000)

        def __setitem__(self, addr, value):
            port.write(addr - 0x50200000, value)

    images, tag = line.inputs(variant, sdk)
    out = StringIO()
    with redirect_stdout(out):
        line.capture(Memory(), images, tag, 8, 800)
    assert line.check(out.getvalue(), images, tag, sdk)["both"] == "a2a203707070a5a571710b0c0d"
