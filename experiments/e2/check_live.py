# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import pytest
from mimic import isa, peers_usb as usb, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim
from live48 import DM, DP, PAIR, PROGS, _pack, match_image
from links import RD, _Receive
from traffic import EXAMPLES, HALF, Traffic, Case
from eth_10base_t import edges, frame
from wire_ipv4 import echo

DUAL = hasattr(R, "CRC_ROUTE")
PROGRAMS = assemble(Path(__file__).with_name("out.pio").read_text())


def symbols(bits):
    return [m | p << 1 for m, p in usb.symbols(bits)]


TOKEN = symbols(usb.token("OUT", 44, 1))
ACK = symbols(usb.handshake("ACK"))


class Ethernet(_Receive):
    def _good(self):
        # The two unused IRQ inputs at 18 and 19 hold the run counter clear.
        return bool(self.host.bus.read(R.sm_reg(0, R.SM_DBG_OSR)) & (1 << 6))


def load(h, dual, before_listen=None):
    eth = Ethernet(h, EXAMPLES)
    reg = R.sm_reg(0, R.SM_PINCTRL)
    h.bus.write(reg, h.bus.read(reg) ^ ((24 ^ 18) << R.PINCTRL_IN_BASE_LSB))
    h.coder_config(nrzi=True, stuff=6, pair=RD, manchester=True)
    h.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True)
    if dual:
        h.crc_route(4)
    h.pin_match({DM: 0, DP: 0})
    h.pin_match({DM: 0, DP: 1}, second=True)
    p = PROGS["in_match"]
    h.load_program(match_image(TOKEN[:-3]), 1)
    cfg = SMConfig.for_program(p).set_in_pins(DM).set_jmp_pin(30)
    h.sm_init(1, cfg.set_in_shift(True, False, 32).set_tx_peek(), initial_pc=p.public["listen"])
    h.put(1, _pack(TOKEN[16:32]))
    h.sm_exec(1, isa.encode_pull())
    h.put(1, _pack(TOKEN[:16]))

    p = PROGRAMS["receive"]
    code = p.instructions.copy()
    if dual:
        code[p.public["crc"]] += 4
    h.load_program(code, 2)
    cfg = SMConfig.for_program(p).set_in_pins(DM).set_jmp_pin(26)
    cfg.set_in_shift(True, True, 32).set_out_shift(True, False, 32)
    cfg.set_set_pins(24, 3).set_sideset_pins(24).set_crc().set_coder()
    h.sm_init(2, cfg)
    h.put(2, 0xc3800000)
    h.sm_exec(2, isa.encode_pull())
    h.sm_exec(2, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
    h.sm_exec(2, isa.encode_set(isa.SET_X, 14))
    h.put(2, 526)
    h.sm_exec(2, isa.encode_pull())
    h.sm_set_config(2, cfg.set_fifo_join("rx"))

    p = PROGRAMS["respond"]
    h.load_program(p, 3)
    cfg = SMConfig.for_program(p).set_set_pins(DM, 2).set_out_pins(DM, 2)
    cfg.set_out_shift(True, False, 32).set_fifo_join("tx").set_tx_link()
    h.sm_init(3, cfg)
    h.sm_set_pins(3, 1 << DP, PAIR)
    h.put(3, _pack(ACK[:-3]))
    h.sm_exec(3, isa.encode_pull())
    h.sm_exec(3, isa.encode_set(isa.SET_X, 15))
    if before_listen:
        before_listen(h, eth)
    eth.listen()
    h.set_enabled(14)
    return eth


def packets():
    # Keep the duration constant, vary the contents and both check bytes.
    for seed in range(256):
        payload = bytes((i * 73 + seed) % 256 for i in range(64))
        data = usb.data("DATA0", payload)
        if len(symbols(data)) == 551:
            yield payload, data


PACKETS = list(packets())
assert len(PACKETS) > 1


def run(offset, fault="", dual=DUAL, varying=False):
    t = Traffic("bad_ethernet" if fault == "eth" else "both", Case(receive_size=68))
    if varying:
        t.rx = frame(echo(offset, 64))
        if fault == "eth":
            t.rx = t.rx[:-1] + bytes([t.rx[-1] ^ 1])
        t.events = []
        for ns, level in edges(t.rx, start=504.7, ppm=100, jitter=5, seed=offset):
            ps = round(ns * 1000)
            t.events.append((ps + (ps % HALF == 0), level))
    payload, original = PACKETS[offset % len(PACKETS)]
    data = original.copy()
    if fault == "usb":
        # Flip a CRC bit without changing the stuffed packet duration.
        for bit in range(1, 17):
            data[-bit] ^= 1
            if len(symbols(data)) == 551:
                break
            data[-bit] ^= 1
        else:
            raise AssertionError("No equal-duration CRC error")
    token = TOKEN if fault != "token" else symbols(usb.token("OUT", 45, 1))
    wave = [x << DM for x in token + [2]*3 + symbols(data) for _ in range(4)]
    start = offset
    final_j = start + len(wave) - 4
    events = iter(t.events)
    event = next(events, None)
    now = level = 0
    live = False

    def line():
        nonlocal now, level, event
        if not live:
            return 0
        while event and event[0] <= now:
            _, level = event
            event = next(events, None)
        now += HALF
        return 0 if fault == "solo" else level << RD

    def pads():
        i = len(sim.oe) - base - start
        return line() | (wave[i] if live and fault != "net" and 0 <= i < len(wave) else 1 << DP)

    base = 0
    sim = Sim(pads=pads, mid=line)
    h = sim.host
    eth = load(h, dual)
    sim.run(24)
    base = len(sim.oe)
    live = True
    sim.run(t.rx_end + 300)
    live = False
    trace = [(o >> DM & 3) if e else -1 for o, e in zip(sim.out[base:], sim.oe[base:])]
    driven = [i for i, x in enumerate(trace) if x >= 0]
    result = eth.poll_raw()
    if fault == "solo":
        assert result is None
        good = False
    else:
        raw, good = result
        assert raw == t.rx
    if fault not in ("token", "net"):
        h.set_enabled(12, False)
        assert h.tx_level(3) == h.rx_level(2) == 8
        words = []
        for _ in range(16):
            h.sm_exec(3, isa.encode_pull())
            h.bus.idle(1)
            words.append(h.bus.read(R.sm_reg(3, R.SM_DBG_OSR)))
        assert b"".join(x.to_bytes(4, "little") for x in words) == payload
    if driven:
        k = final_j + 8
        assert driven == list(range(k-1, k+76))
        assert all(sim.oe[base+i] == PAIR for i in driven)
        assert trace[k-1:k+76] == [2] + [x for x in ACK for _ in range(4)]
        assert driven[-1] < t.rx_nominal_ps[-1] // (2*HALF)
    if fault or dual:
        assert good == (fault not in ("eth", "solo"))
        assert bool(driven) == (fault in ("solo", "eth", "") and
                                (dual or fault == "solo"))
    else:
        assert good == (offset >= 114)
        assert bool(driven) == (offset < 114)
    print(offset, final_j, int(good), int(bool(driven)))


@pytest.mark.parametrize("start", range(25, 507))
def test_sweep(start):
    run(start)


@pytest.mark.parametrize("fault", ["solo", "net", "usb", "token", "eth"])
def test_control(fault):
    run(333, fault)
