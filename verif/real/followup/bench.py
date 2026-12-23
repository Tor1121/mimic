"""Use the original resampler, bus trace format, RTL and scoring functions."""

import sys
from pathlib import Path
import subprocess
import struct
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import play
from score import actual, ERROR
from mimic.drivers import passive, i2c_clone
from mimic.model import Mimic
from mimic.host import Host, ModelBus


def pd_decode(words):
    driver, _ = play.archive("usb_power_delivery")
    return [
        p[1].hex() if p is not None else ERROR
        for p in passive.pd_messages(words, driver.packet)
    ]


def spi_in_range(t, v, config, clock):
    # Same estimator as the baseline clock selection. Five instructions
    # per incoming bit. Never try out both receivers on a recording.
    periods = np.diff(t[:-1][(v & 2 != 0) & (np.roll(v, 1) & 2 == 0)])
    return len(periods) > 0 and passive.spi_supported(
        np.percentile(periods, 5) * clock / config[0]
    )


def i2c_in_range(t, v, config, clock):
    # Short marks may pass between simultaneous pair observations.
    # Use the edge watcher on buses requiring the shorter response.
    starts = np.flatnonzero((v[1:] == 2) & (v[:-1] == 3)) + 1
    if not len(starts):
        return False
    hz = config[0]
    widths = np.diff((t * clock + hz - 1) // hz)
    return passive.i2c_supported(min(widths[starts - 1]), min(widths[starts]))


def receive(kind, config, t, v):
    _, sm, irq, clock, lengths = play.stimulus(kind, config, t, v)
    trace = bytearray()

    class Chip(Mimic):
        def step(self, pads_in=0, bus=None, mid=None):
            result = super().step(pads_in, bus, mid)
            op = 0 if bus is None else 1 if bus[0] == "w" else 2
            trace.extend(
                struct.pack(
                    "<HBBI",
                    pads_in,
                    op,
                    bus[1] if bus else 0,
                    (bus[2] if op == 1 else result or 0) & 0xFFFFFFFF,
                )
            )
            return result

    idle = {"spi": 4, "i2c": 3, "caliper": 0}.get(kind, 1)
    h = Host(ModelBus(Chip(), pads=lambda: idle))
    p = play.program("passive_rx")
    if kind == "spi":
        periods = np.diff(t[:-1][(v & 2 != 0) & (np.roll(v, 1) & 2 == 0)])
        ticks = np.percentile(periods, 5) * clock / config[0]
        passive.capture(
            h, sm, passive.spi_program(p, ticks, bool(np.any(v & 4))), 0, clock
        )
    elif kind == "dmx512":
        play.dmx.DmxRx(h, sm, p["dmx_capture"], 0, clock)
    elif kind == "i2c":
        i2c_clone.I2CListener(
            h, p["i2c_capture"], play.program("i2c_clone")["i2c_listen"], 0
        )
    else:
        name = "sensor" if kind == "am230x" else kind
        passive.capture(h, sm, p[name + "_capture"], 0, clock)
    if kind == "am230x":
        for pad, n in zip(v, lengths):
            if not pad and n >= 100:
                trace.extend(struct.pack("<HBBI", 0, 1, 0x26, 39))
                n -= 1
            trace.extend(struct.pack("<HBBI", pad, 3, 0, n))
    else:
        data = np.empty(
            len(v), dtype=[("pads", "<u2"), ("op", "u1"), ("addr", "u1"), ("n", "<u4")]
        )
        data["pads"], data["op"], data["addr"], data["n"] = v, 3, 0, lengths
        trace.extend(data.tobytes())
    if kind == "uart":
        # Stop the SM and finish the pending host poll. No new frame.
        h.bus.pads = lambda: int(v[-1])
        passive.stop_capture(h, sm)
        trace.extend(struct.pack("<HBBI", int(v[-1]), 3, 0, 8))
    output = subprocess.check_output(
        [play.HERE / "obj_dir/Vreplay_top", str(sm), str(irq)], input=trace
    )
    words = [int(line.split()[1]) for line in output.splitlines()]
    if kind == "caliper":
        return ["%s%s" % passive.caliper(word) for word in words]
    return actual(kind, words)
