# SPDX-License-Identifier: Apache-2.0
"""Boundary, damaged-packet and checksum checks for the one-chip program."""
import argparse
from functools import partial
from hashlib import sha256
import json
from pathlib import Path

from mimic import regs
from mimic.store import StoreBus, StoreHost
from peers import FAULTS, Options, Peers, reply_frame
from single import arm, REPLY
from turn import REQUEST, ANSWER, DURATION, Tape, run, replay


def all_ids():
    """Model only the ID subtraction, independently form the actual IPv4 header."""
    start = int.from_bytes(REPLY[24:26], "little")
    for ident in range(65536):
        wire = int.from_bytes(ident.to_bytes(2, "big"), "little")
        value = start
        for _ in range(4):
            low, wire = wire & 15, wire >> 4
            reduced = (value - low - int(value < low)) & 65535
            value = (reduced >> 4) | ((reduced & 15) << 12)
        expected = reply_frame(ANSWER, ident=ident)[24:26]
        assert value.to_bytes(2, "little") == expected, (ident, value, expected.hex())


def _launch(host, *, idle):
    arm(host, variable_ip=True)
    if idle:
        host.bus.idle(idle)


def deadlines(simulators):
    """Predict from silence, before stimulating arrivals near each boundary."""
    limits = {}
    for kind, fault in (("in", "usb_silence"), ("ack", "no_ack")):
        model = Tape()
        bus = StoreBus(model, lambda: 8)
        arm(StoreHost(bus, model.n_sm))
        peer = Peers(REQUEST, ANSWER, Options(fault=fault))
        events = []
        for tick in range(DURATION):
            mid, pads = peer.step(model.pads_out, model.pads_oe)
            sm = model.sm[1]
            end = sm.wdt_cnt == sm.wdt_limit
            model.step(pads, mid=mid)
            if end and sm.pc == sm.wdt_vec:
                assert sm.wdt_limit == 63
                events.append(tick)
        irq = bus.read(regs.IRQ)
        bus.read(regs.FLEVEL)
        bus.read(regs.PAGE_LOAD)
        peer.finish(irq)
        for sim in simulators:
            replay(sim, model.raw)
        event, = events
        j = peer.usb[-1]["stop"] - 4
        # Two synchronization clocks from the wire to WAIT PIN.
        limits[kind] = event - 2 - j
        assert 64 <= limits[kind] < 72
        print(kind, "EOP J", j, "model watchdog", event, "last gap", limits[kind],
              len(model.raw)//16, sha256(model.raw).hexdigest(), flush=True)
    return limits


def trials(section, limits):
    if section == "launch":
        saved = json.loads(Path(__file__).with_name("kernel.json").read_bytes())["cases"][0]
        for idle in range(4):
            yield str(idle), dict(setup=partial(_launch, idle=idle),
                                 reply=bytes.fromhex(saved["reply"]),
                                 service=lambda _: bytes.fromhex(saved["rx"]["bytes"]))
    elif section == "damage":
        for fault in FAULTS:
            yield fault, dict(cfg=Options(fault=fault))
    elif section == "timing":
        for kind, limit in limits.items():
            for gap in (8, 18, 30, 63, *range(64, 74)):
                cfg = Options(**{"gap_"+kind: gap})
                yield kind+"_"+str(gap), {"cfg": cfg, "late_"+kind: gap > limit}
    elif section == "ids":
        for ident in (0, 1, 0x5f4a, 0xb6ba, 0xb6bb, 0xb6bc, 0xffff):
            for damage in ("", "ip"):
                name = "id_%04x_%s" % (ident, damage or "clean")
                yield name, dict(setup=partial(arm, variable_ip=True), cfg=Options(fault=damage),
                                 service=lambda raw, i=ident, f=damage: reply_frame(ANSWER, f, ident=i))
    elif section == "ethernet":
        for phase in range(24):
            for ppm in (-100, 100):
                yield "phase_%d_%d" % (phase, ppm), dict(cfg=Options(phase=phase, ppm=ppm))


def check(sections, simulators):
    for section in sections:
        if section == "ids":
            all_ids()
            print("All 65536 arithmetic checks passed", flush=True)
        count, duration, passed = 0, 0, []
        combined = sha256()
        limits = deadlines(simulators) if section == "timing" else {}
        for name, options in trials(section, limits):
            try:
                item, _, tape = run(**options)
            except Exception:
                print("Failed", section, name, flush=True)
                raise
            if section == "launch":
                expected = (578, 580, 579)[int(name) % 3]
                assert item["overlap"] == [[expected, 656]]
                print("Idle", name, "observed", item["pins_sha256"], flush=True)
            for sim in simulators:
                replay(sim, tape)
            combined.update(tape)
            duration += item["replay_clocks"]
            count += 1
            if item["completed"]:
                passed.append(name)
            print(name, "completed" if item["completed"] else "blocked",
                  hex(item["irq"]), item["replay_sha256"], flush=True)
        print(json.dumps(dict(section=section, trials=count, completed=passed, clocks=duration,
                              rtl_matches=len(simulators), combined_sha256=combined.hexdigest())),
              flush=True)


if __name__ == "__main__":
    sections = ("damage", "timing", "ids", "launch", "ethernet")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", action="append", choices=sections)
    ap.add_argument("--sim", type=Path, action="append", default=[])
    args = ap.parse_args()
    check(args.only or sections, args.sim)
