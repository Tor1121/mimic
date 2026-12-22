# SPDX-License-Identifier: Apache-2.0
"""Synthetic negative controls for the exact D3J board entry point. No Pico."""
from contextlib import redirect_stdout
from io import StringIO
import json

from check import require
import followup as f
from review import MODULUS, forecast, lag, read
from rule import Bus, Rule


class Port:
    """Fake machine, time, signed mem32 and external registers."""
    def __init__(self, fault=None, rule=Rule()):
        self.bus = Bus(rule, pause=160)
        self.bus.debug = 0x101
        for i, sm in enumerate(self.bus.sm):
            sm.pc, sm.divider = 21 + i, 7 + i
            sm.execctrl = (27 << 12) | (3 << 7)
            sm.mapping |= i
            sm.x, sm.y, sm.osr = 5, 6, 7
        self.mem32 = self
        self.fault = fault
        self.writes = self.pulses = 0
        self.masked = False
        self.values = {0x40014004 + 8*i:31 for i in range(30)}
        self.values[0x40000000] = 0x20002927
        self.values[f.BASE + f.INFO] = 0x200404
        for offset in (0x12c, 0x130, 0x138, 0x13c, 0xfc, 0x114):
            self.values[f.BASE + offset] = 0

    def __getitem__(self, address):
        if address in self.values:
            return self.values[address]
        v = self.bus.read(address - f.BASE)
        if self.fault == "counter" and address == f.BASE + f.RX0 and v != 19:
            v = f.MASK - 1
        return v if v < 1 << 31 else v - (1 << 32)

    def __setitem__(self, address, data):
        reg = address - f.BASE
        require(0 <= data <= f.MASK and 0 <= reg <= 244 and reg % 4 == 0, "write escaped PIO0")
        if reg in (f.CMD0, f.CMD1) or f.MEM <= reg < f.CLK0:
            # No destination can affect pins, and side-set is disabled.
            require(data < 32 or data in (f.PULL_FREE, 0x0040, 0xa0c1, 0x8000, 0xe033, 0xe036,
                                          0xa02b, 0xe029, 0xc004, 0xc024, 0xc005, f.NOP,
                                          0xa023, 0xa043, 0xa0e3,
                                          f.NOP | 5 << 8, f.NOP | 31 << 8), "unexpected word")
        elif reg in (220, 244):
            require(data >> 29 == 0, "side-set enabled")
        else:
            require(reg in (f.CTRL, f.IRQ, f.FDEBUG, 200, 204, 208, 224, 228, 232),
                    "unexpected register")
        self.writes += 1
        if self.fault == "interrupt-irq" and reg == f.IRQ and data == 16:
            require(self.bus.irq == 16, "interruption targeted the wrong phase")
            raise KeyboardInterrupt
        if self.masked and data == 0x303:
            self.pulses += 1
            if self.fault == "missing":
                data = 0x301
            if self.fault == "surplus":
                self.bus.sm[1].divider = 1
        self.bus.write(reg, data)
        if self.fault == "interrupt-pulse" and self.masked and data == 0x303:
            raise KeyboardInterrupt

    def disable_irq(self):
        require(not self.masked, "nested mask")
        self.masked = True
        return 5

    def enable_irq(self, state):
        require(self.masked and state == 5 and not self.bus.enable, "incorrect restore")
        self.masked = False

    def sleep_us(self, us):
        require(not self.masked and us == 20, "unexpected pause")
        if self.fault == "interrupt-pair":
            require(self.bus.enable == 3, "pair was already stopped")
            raise KeyboardInterrupt
        self.bus.run(32 if self.fault == "short" else self.bus.pause_length)

    def ticks_us(self):
        return self.bus.clock // 8

    def ticks_diff(self, now, then):
        if self.masked and self.fault == "time":
            return 7812
        if self.fault == "wrap" and not self.bus.enable:
            return 1 << 29
        return now - then

    def freq(self):
        return 8000000


def transcript(port, name="RP2040"):
    buf = StringIO()
    with redirect_stdout(buf):
        f.board(port, port, name)
    return buf.getvalue()


def reject(fn, exception, match=""):
    try:
        fn()
    except exception as exc:
        require(match in str(exc), str(exc))
    else:
        raise ValueError("Accepted a negative control")


def clean(port):
    b = port.bus
    require(not port.masked and not b.enable and not b.irq and not b.out and not b.oe
            and not any(b.mem) and all(not s.rx and not s.tx for s in b.sm), "cleanup")
    require(b.debug == 0x101, "debug flags lost")
    for i, s in enumerate(b.sm):
        require((s.pc, s.divider, s.execctrl, s.mapping, s.shiftctrl) ==
                (21+i, 7+i, (27 << 12) | (3 << 7), (5 << 26) | i, 0xc0000), "config")
        require(not any([s.x, s.y, s.osr, s.isr, s.waiting, s.delay, s.slot]), "scratch state")


def audit():
    want = forecast()
    port = Port()
    data = transcript(port)
    clean(port)
    good = read(data.replace("\n", "\r\n"), want)
    require(not good["differences_predicted_observed"], "board/body disagreement")
    require(port.pulses == 39 and len(want) == 68, "wrong pulse or row count")
    require([want["nop-"+stage] for stage in ("initial", "issued", "stopped", "high",
                                               "clear", "first", "second")] ==
            [0xc024, 0x0110e029, 0x0110e029, 0x0110e029, 0x0100e029, 0x0100e029, 0x02000002],
            "timestamp control")
    require([want["delay-"+k] for k in ("base", "restart", "nop", "long")] == [6,1,6,6],
            "delay control")

    lines = data.splitlines()
    bad = [lines[1:], lines[:-1], lines + lines[-1:], lines[:3] + lines[4:],
           [lines[0], lines[2], lines[1], *lines[3:]], lines + ["D3Jbroken"]]
    for old,new in (("pc02-none", "pc02-offset"), ("pc29-a ", "bad-name "),
                    ("00000000", "0000000x"), ("RP2040", "other")):
        bad.append(data.replace(old, new).splitlines())
    for sample in bad:
        reject(lambda:read("\n".join(sample), want), ValueError)

    changed = data.replace("pc02-a 00000001", "pc02-a 00000000")
    summary = read(changed, want)
    require(summary["pc_lag_mod_28768_or_null_if_inconsistent"]["a"] is None, "wrong parity")
    require(list(summary["differences_predicted_observed"]) == ["pc02-a"], "parity not seen")
    changed = data.replace("x-both 00000000", "x-both 00000002")
    require(read(changed, want)["control_failures"] == ["x-both"], "broken control")
    changed = data.replace("nop-first 0100e029", "nop-first 02000002")
    require(list(read(changed, want)["differences_predicted_observed"]) == ["nop-first"],
            "off by one tick")

    overrides = [(f.BASE + i, value) for i,value in
                 [(0, 1), (12, 1), (48, 16), (64, 1), (68, 0), (204, 1 << 31), (276, 1 << 17),
                  (0x12c, 1), (0x130, 1), (0x138, 1), (0x13c, 1)]]
    overrides += [(0x40014004+29*8, 6), (0x40000000, 0x40092927)]
    for addr,value in overrides:
        test = Port()
        test.values[addr] = value
        reject(lambda:transcript(test), RuntimeError)
        require(test.writes == 0, "failed preflight wrote registers")
    other = Port()
    reject(lambda:transcript(other, "RP2350"), RuntimeError, "RP2040 only")
    require(other.writes == 0, "wrong chip touched")
    for fault, message in (("missing", "marker"), ("surplus", "marker"), ("time", "interval"),
                           ("short", "window"), ("wrap", "wrap"), ("counter", "progress")):
        test = Port(fault)
        reject(lambda:transcript(test), RuntimeError, message)
        clean(test)
    for suffix in ("pair", "pulse", "irq"):
        test = Port("interrupt-" + suffix)
        reject(lambda:transcript(test), KeyboardInterrupt)
        clean(test)

    require(forecast(Rule(keep_irq=False))["nop-high"] == 0x02100002, "dropped IRQ not detected")
    require(forecast(Rule(release_poll=False))["wait-first"] == 0x02000002, "poll not detected")
    require(forecast(Rule(charge_delay_tick=True))["delay-nop"] == 5, "consumed tick not detected")
    require(forecast(Rule(keep_delay=False))["delay-nop"] == 1, "lost delay not detected")
    losses = (0, 1, 3, 5, 17, 31, 33)
    for loss in losses:
        observed = forecast(Rule(restart_loss=loss))
        for case in ("a", "b", "aaa", "bbb"):
            n = loss * len(case)
            require(lag(observed, case) == n and observed["x-"+case] == n, "wrong lag")
            require(observed["pc02-"+case] == loss % 2, "old parity")
    for n in (0, 1, 32, 9001, MODULUS-1, MODULUS, MODULUS+19):
        residues = {f"pc{size:02d}-a":n % size for size in f.LENGTHS}
        require(lag(residues, "a") == n % MODULUS, "wrong residue")
    return dict(mode="synthetic", rows=len(want), pulses=port.pulses,
                malformed=len(bad), edited=3, preflight=len(overrides)+1,
                timing_or_counter_failures=6, interrupted=3, restart_losses=losses)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
