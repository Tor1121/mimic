# SPDX-License-Identifier: Apache-2.0
"""Wire the host to the unmodified USB device example on a second chip."""
import argparse
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import subprocess

import mimic
from mimic.asm import assemble
from mimic.drivers.usb_device import Control, UsbDevice
from mimic.store import MimicStore, StoreBus, StoreHost

from startup import arm, DEVICE, CONFIG, ADDRESS
from examine import inspect

PROGRAMS = assemble((Path(mimic.__file__).resolve().parents[1] / 'examples/usb_device.pio').read_text())


class Tape(MimicStore):
    """Record only bus transactions, pin samples and observable answers."""
    def __init__(self):
        super().__init__()
        self.raw = bytearray()

    def step(self, pads_in=0, bus=None, mid=None):
        answer = super().step(pads_in, bus, mid)
        flags, address, data = int(mid is not None), 0, 0
        if bus:
            address = bus[1]
            if bus[0] == "w":
                flags |= 2
                data = bus[2]
            else:
                flags |= 4
                if answer is not None:
                    flags |= 8
                    data = answer
        self.raw.extend(pack("<HHBBIHBxxx", pads_in, mid or 0, flags, address, data & 0xFFFFFFFF,
                             self.pads_out, self.pads_oe))
        return answer


def replay(simulator, trace):
    actual = subprocess.run([str(simulator)], input=trace, capture_output=True)
    assert actual.returncode == 0, (actual.stdout, actual.stderr)
    assert actual.stdout == f"{len(trace)//16} clocks identical\n".encode()


class Wire:
    def __init__(self):
        self.host = Tape()
        self.device = Tape()
        self.clock = None

    def sample(self):
        if self.clock is None:
            return 8
        h, d = self.host, self.device
        ho, do = h.pads_oe & 12, d.pads_oe & 12
        assert ho in (0, 12) and do in (0, 12) and not ho & do, self.clock
        pins = (h.pads_out if ho else d.pads_out if do else 8) & 12
        h.step(pins)
        self.clock += 1
        return pins


def run(report, quick, *, verbose=False, delay=0):
    assert report is None or len(report) == 8
    assert 0 <= delay <= 1500
    wire = Wire()
    h, d = wire.host, wire.device
    dbus = StoreBus(d, wire.sample)
    function = UsbDevice(StoreHost(dbus, d.n_sm), PROGRAMS, dp=3, clk_hz=48_000_000,
                         full_speed=True, interrupt_in=1)
    control = Control(function, {(1, 0): DEVICE, (2, 0): CONFIG})
    task = arm(StoreHost(StoreBus(h, lambda: 8), h.n_sm), quick=quick)
    hstart, dstart = len(h.raw)//16, len(d.raw)//16
    stamp = sha256(h.raw).hexdigest()
    configured = queued = None
    events = []
    wire.clock = 0
    period, reset_ticks = (8192, 1) if quick else (48000, 11)
    stop = (reset_ticks + task.frame + 1)*period + 7000
    progress = 0
    while wire.clock + 400 < stop:
        dbus.idle(32)
        event = control.poll()
        if event and (not events or event[0] != 'RESET' or events[-1][1] != 'RESET'):
            events.append((wire.clock, event[0], event[1].hex() if len(event) > 1 else ''))
            if verbose:
                print(events[-1], flush=True)
        if control.configuration == 1 and configured is None:
            configured = wire.clock
        if configured is not None and queued is None and wire.clock - configured >= delay:
            if report is None:
                print(f"Configuration accepted at {configured}. Enter eight report bytes in hex.", flush=True)
                report = bytes.fromhex(input())
                if len(report) != 8:
                    raise ValueError("Need an eight-byte report")
            queued = wire.clock
            function.interrupt.queue(report)
        if verbose and wire.clock >= progress:
            print('progress', wire.clock, configured, function.addr, h.irq, h.hold,
                  [m.pc for m in h.sm], flush=True)
            progress += 1024 if quick else 48000
    dbus.idle(stop-wire.clock)
    assert wire.clock == stop
    assert len(h.raw)//16 == hstart+stop and len(d.raw)//16 == dstart+stop
    assert set(h.raw[hstart*16+4::16]) == {0}
    return dict(hstart=hstart, dstart=dstart, setup_sha256=stamp, duration=stop,
                address=function.addr, configuration=control.configuration,
                configured=configured, queued=queued, events=events, host_irq=h.irq, device_irq=d.irq,
                packets=len(task.turns), report=report.hex(), quick=quick), h.raw, d.raw


def check(meta, host, device):
    receipt, packets = inspect(host, device, quick=meta["quick"], report=meta["report"])
    assert receipt["host"]["setup"] == meta["hstart"] and receipt["device"]["setup"] == meta["dstart"]
    assert meta["setup_sha256"] == receipt["host"]["setup_sha256"]
    assert meta["duration"] == receipt["session"]
    assert meta["packets"]+4 == len(packets)
    assert (meta["address"], meta["configuration"]) == (ADDRESS, 1)
    assert meta["configured"] <= meta["queued"] < packets[-3]["k"]
    assert [name for _, name, _ in meta["events"]] == ["RESET", "SETUP", "OUT", "SETUP",
                                                      "SETUP", "OUT", "SETUP"]
    assert [data for _, name, data in meta["events"] if name == "SETUP"] == [
        packets[i+1]["value"] for i, p in enumerate(packets) if p["name"] == "SETUP"]
    return dict(receipt, configured=meta["configured"], queued=meta["queued"],
                status_end=packets[-5]["end"], events=meta["events"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path, help="New output directory")
    cli.add_argument("--quick", action="store_true", help="Shorten reset and recovery for fault tests")
    cli.add_argument("--sim", type=Path, action="append", required=True, help="Vreplay_top, repeatable")
    cli.add_argument("--report", type=bytes.fromhex, help="Eight bytes in hex, default is to ask after SETUP")
    cli.add_argument("--delay", type=int, default=0, help="Minimum queue delay after setup, 0 to 1500 clocks")
    cli.add_argument("--verbose", action="store_true")
    args = cli.parse_args()
    args.out.mkdir()
    meta, h, d = run(args.report, args.quick, verbose=args.verbose, delay=args.delay)
    verdict = check(meta, h, d)
    for name, trace in (("host", h), ("device", d)):
        (args.out/(name+".bin.gz")).write_bytes(compress(trace, mtime=0))
        for sim in args.sim:
            replay(sim.resolve(), trace)
            print(name, sim, len(trace)//16, "clocks identical", flush=True)
    text = json.dumps(verdict, indent=2)
    (args.out/"receipt.json").write_text(text+"\n")
    print(text)


if __name__ == "__main__":
    main()
