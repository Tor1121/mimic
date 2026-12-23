"""Original and separately phased versions of the two slow-corner pin tests."""
import os
from pathlib import Path
import re

import cocotb
from cocotb.triggers import RisingEdge, Timer, ValueChange
from cocotb.utils import get_sim_time

import test
import test_experiment


# Same external delay as 20% of the 48 MHz signoff period, rounded to 1 ps.
INPUT_PS = 4167


# Test-relative transition times from the 20 ns stimulus. In the optional
# replay put only these edges back on the clock, leaving the rest phased.
REPLAY_NS = {2: (960180,), 5: (951720, 962300, 982500, 1001260)}


class BusInput:
    """Shift selected peer outputs only. Both peers write once per clock."""

    def __init__(self, signal, delay, mask, replay=None):
        self.signal = signal
        self.delay = delay
        self.mask = mask
        self.last = None
        self.start = int(get_sim_time(unit="ps"))
        self.replay = replay
        self.pending = {1000 * t for t in REPLAY_NS.get(replay, ())}

    @property
    def value(self):
        return self.signal.value

    @value.setter
    def value(self, value):
        previous = self.last
        self.last = value
        if previous is None:  # start() initializes the port before reset
            self.signal.value = value
            return
        changed = previous ^ value
        if not changed:
            return
        mask = self.mask
        elapsed = int(get_sim_time(unit="ps")) - self.start
        if elapsed in self.pending:
            self.pending.remove(elapsed)
            bit = 1 << self.replay
            assert changed & bit and bool(value & bit) == (self.replay == 5)
            mask &= ~bit
        if changed & ~mask:
            self.signal.value = (previous & mask) | (value & ~mask)
        if changed & mask:
            cocotb.start_soon(self.drive(value))

    async def drive(self, value):
        await Timer(self.delay, unit="ps")
        self.signal.value = value


class PeerPins:
    def __init__(self, dut, delay, mask, replay=None):
        self.dut = dut
        self.uio_in = BusInput(dut.uio_in, delay, mask, replay)

    def __getattr__(self, name):
        return getattr(self.dut, name)


def cells(netlist):
    """Resolve capture cells by Q net. The two layouts use different names."""
    found = {}
    for cell, pins in re.findall(r" sg13cmos5l_df\w+ (\w+) \((.*?)\);", netlist, re.S):
        match = re.search(r"\.Q\(\\?([^ )]+)", pins)
        if match:
            found[match[1]] = cell
    return found


async def watch(signal, name, start, stream, clock=False):
    while True:
        await (RisingEdge(signal) if clock else ValueChange(signal))
        print(int(get_sim_time(unit="ps")) - start, name, signal.value, file=stream)


def observe(dut, bits, stream):
    start = int(get_sim_time(unit="ps"))

    def add(signal, name, clock=False):
        cocotb.start_soon(watch(signal, name, start, stream, clock))

    for name in ("uio_in", "uio_out", "uio_oe", "ui_in", "rst_n"):
        add(getattr(dut, name), name)
    instances = cells(Path("dut.v").read_text())
    for bit in bits:
        for stage in (0, 1):
            net = f"u_core.sync{stage}[{bit}]"
            cell = instances[net]
            ff = dut.user_project[cell]
            add(ff.Q, net)
            if stage == 0:
                add(ff.D, cell + ".D")
                add(ff.CLK, cell + ".CLK", True)
    for net, cell in instances.items():
        if re.search(r"\.(cod_rx_level|d_isr\[31\]|div_cnt\[[01]\]|pc\[\d\]|pad_oe\[4\])$", net):
            add(dut.user_project[cell].Q, net)


def register(body, bits, variant):
    # Only the first pin is advanced by a capture edge in the original
    # slow run. The second is a negative control for the one-pin experiment.
    period, delay, mask = {
        "original": (20, 0, 0),
        "phased": (20, INPUT_PS, 0xff),
        "replay": (20, INPUT_PS, 0xff),
        "slower": (32, 0, 0),
        "first_only": (20, 1000, 1 << bits[0]),
        "other_only": (20, INPUT_PS, 1 << bits[1]),
    }[variant]
    name = body.__name__ + "_" + variant

    async def run(dut):
        await Timer(1, unit="ps")  # wait for the one time-zero SDF annotation
        old = test.CLK_NS
        try:
            test.CLK_NS = period
            with open(name + ".txt", "x") as trace:
                observe(dut, bits, trace)
                bit = bits[0] if variant == "replay" else None
                pins = PeerPins(dut, delay, mask, bit) if delay else dut
                try:
                    await body(pins)
                finally:
                    if bit is not None:
                        assert not pins.uio_in.pending, "replay did not exercise the selected edges"
        finally:
            test.CLK_NS = old

    run.__name__ = run.__qualname__ = name
    globals()[name] = cocotb.test()(run)


for mode in os.getenv("IO_PHASES", "original,phased").split(","):
    register(test_experiment.can_mixed.func, (5, 4), mode)
    register(test.usb_control_read.func, (2, 3), mode)
