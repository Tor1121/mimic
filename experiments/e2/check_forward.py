# SPDX-License-Identifier: Apache-2.0
"""A one-shot, two-input release of a serial command, with neither host nor DMA."""
from pathlib import Path
import pytest
from check_live import (ACK, DM, DP, DUAL, HALF, PACKETS, PAIR, RD, TOKEN, Case,
                        Sim, Traffic, assemble, isa, load, symbols)
from mimic import regs as R
from mimic.host import SMConfig

TX = 8
PROGRAM = assemble(Path(__file__).with_name("forward.pio").read_text())["forward"]


def limit_ethernet(h, eth):
    # Only while parked, before IRQ5. Replace the six original bit-budget
    # instructions in place. With IN right and OUT left, X gets 17 << 5.
    h.set_enabled(1, False)
    h.load_program([isa.encode_set(isa.SET_X, 17),
                    isa.encode_in(isa.SRC_NULL, 5), isa.encode_in(isa.SRC_X, 5),
                    isa.encode_mov(isa.MOVD_OSR, 0, isa.SRC_ISR),
                    isa.encode_out(isa.OUT_X, 10),
                    isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_NULL)], 0, offset=2)
    eth.ROOM = 544
    h.set_enabled(1)


def arm(h, *, exact=False):
    eth = load(h, DUAL, limit_ethernet if exact else None)
    h.set_enabled(15, False)
    # The original receiver has 21 words. Preserve X (frame length) and
    # OSR (verdict) for independent readback after the serial output ends.
    reg = R.sm_reg(0, R.SM_EXECCTRL)
    top = R.EXECCTRL_WRAP_TOP_LSB
    cfg = h.bus.read(reg)
    assert (cfg >> top) & 31 == 20
    extra = [isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR),
             isa.encode_out(isa.OUT_NULL, 25), isa.encode_out(isa.OUT_Y, 1),
             isa.encode_mov(isa.MOVD_OSR, 0, isa.SRC_ISR),
             isa.encode_jmp(isa.JMP_NOT_Y, 0)]
    if exact:
        # A short frame leaves a positive counter. An extra bit wraps X.
        extra += [isa.encode_jmp(isa.JMP_NOT_X, 28), isa.encode_jmp(isa.JMP_ALWAYS, 0)]
    extra.append(isa.encode_irq(False, False, 3))
    h.load_program(extra, 0, offset=21)
    h.bus.write(reg, (cfg & ~(31 << top)) | ((20 + len(extra)) << top))
    # The ACK word and count are already in OSR and X.
    h.load_program(PROGRAM, 3)
    tx = SMConfig.for_program(PROGRAM).set_sideset_pins(TX)
    tx.set_set_pins(DM, 2).set_out_pins(DM, 2)
    tx.set_out_shift(True, False, 32).set_fifo_join("tx").set_tx_link()
    h.sm_set_config(3, tx)
    h.set_enabled(15)
    return eth


def expected(payload):
    return [v for b in payload for v in [0, *((b >> k) & 1 for k in range(8)), 1]
            for _ in range(8)]


def stimulus(offset, fault, size=68):
    traffic = Traffic("bad_ethernet" if fault in ("eth", "both") else "both", Case(receive_size=size))
    payload, bits = PACKETS[offset % len(PACKETS)]
    bits = list(bits)
    if fault in ("usb", "both"):
        for i in range(1, 17):
            bits[-i] ^= 1
            if len(symbols(bits)) == 551:
                break
            bits[-i] ^= 1
        else:
            raise AssertionError("no equal duration error")
    usb = [v << DM for v in TOKEN + [2]*3 + symbols(bits) for _ in range(4)]
    return traffic, payload, usb


@pytest.mark.parametrize("offset", [25, 113, 114, 333, 506])
@pytest.mark.parametrize("fault", ["clean", "usb", "eth", "both"])
def test_release(offset, fault):
    release(offset, fault)


def release(offset, fault, size=68, *, exact=False, image=None):
    traffic, payload, usb = stimulus(offset, fault, size)
    events = iter(traffic.events)
    event = next(events)
    live = False
    now = level = 0

    def line():
        nonlocal now, level, event
        if not live:
            return 0
        while event and event[0] <= now:
            _, level = event
            event = next(events, None)
        now += HALF
        return level << RD

    def pads():
        i = len(sim.oe) - base - offset if live else -1
        return line() | (usb[i] if 0 <= i < len(usb) else 1 << DP)

    sim = Sim(pads=pads, mid=line)
    if image is not None:
        from mimic.drivers import e2_command
        assert exact and DUAL
        e2_command.arm(sim.host, image)
    else:
        eth = arm(sim.host, exact=exact)
    sim.run(24)
    base = len(sim.oe)
    live = True
    duration = traffic.rx_end + 6000
    # Instrument every host cycle. Count coincident updates of the two
    # distinct CRC states, in addition to observing both wire verdicts.
    step = sim.model_bus._step
    simultaneous = []

    def silent(bus):
        assert bus is None
        core = sim.model.core
        if DUAL:
            a, b = core.crc_reg, core.aux.crc_reg
        result = step(bus)
        if DUAL and core.crc_en and core.aux.crc_en and a != core.crc_reg and b != core.aux.crc_reg:
            simultaneous.append(len(sim.oe) - base - 1)
        return result

    sim.model_bus._step = silent
    sim.run(duration)
    sim.model_bus._step = step
    live = False
    assert len(sim.oe) - base == duration
    serial = sim.wave(TX)[base:]
    ack = [(i, v >> DM & 3) for i, (v, e) in enumerate(zip(sim.out[base:], sim.oe[base:])) if e & PAIR]
    start = offset + len(usb) + 3
    reference = list(enumerate([2] + [x for x in ACK for _ in range(4)], start))
    if image is None:
        raw, good = eth.poll_raw()
        assert raw == (traffic.rx[:68] if exact else traffic.rx)
    else:
        good = fault in ("clean", "usb") and size == 68
        assert e2_command.accepted_frame(sim.host) == (traffic.rx if good else None)
    if DUAL:
        assert len(simultaneous) > 20
        if image is None:
            assert good == (fault in ("clean", "usb") and (not exact or size <= 68))
        assert ack == (reference if fault in ("clean", "eth") else [])
    if fault == "clean" and DUAL and (not exact or size == 68):
        first = serial.index(0)
        assert first > traffic.rx_nominal_ps[-1] // (2*HALF)
        if size == 68 and offset == 333:
            assert first == 2965 + int(exact)
            window = [pc[0] for pc in sim.pc[base+2960:base+2964]]
            assert window == ([25, 26, 28, 0] if exact else [25, 26, 0, 1])
        full = [1] * duration
        for i in range(64):
            idx = first + i * 81 + 2 * (i // 4)
            full[idx:idx+80] = expected(payload[i:i+1])
        assert serial == full
        assert all(serial[idx+80:])
        assert sim.host.tx_level(3) == sim.host.rx_level(2) == 0
    else:
        assert all(serial)
    print(offset, fault, duration, len(simultaneous), int(good), len(ack), serial.count(0))
    return not all(serial)
