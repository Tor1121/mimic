"""Rehearse PIO logic on the existing instruction model, with ideal FIFO service.
No estimate of RP2040 DMA latency or exception timing comes from this test."""

import ctypes
import subprocess
from pathlib import Path

import pytest
from mimic import isa
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim

import vectors as v

HERE = Path(__file__).parent
PIO = assemble((HERE / "bench.pio").read_text())


@pytest.fixture(scope="module")
def crc(tmp_path_factory):
    lib = tmp_path_factory.mktemp("crc") / "test.so"
    subprocess.run(
        ["cc", "-std=c11", "-shared", "-fPIC", "-O3", "-I", str(HERE), "-x", "c", "-", "-o", str(lib)],
        input=b"""
        #include "crc.h"
        #include "templates.h"
        void frame(unsigned char *p, int answer) { ping_frame(p,answer); }
        unsigned encode(unsigned v, unsigned n) { return nrzi(v,n); }
        static uint16_t tail[65536];
        void init(void) { build_crc(); build_tail(tail); }
        unsigned usb(unsigned a, unsigned b) {
            return fold_usb(32,1,b,fold_usb(32,0,a,0,tail),tail);
        }
        unsigned short_usb(unsigned a, unsigned b) {
            unsigned crc = fold_usb(16,0,0xffff0000|(a>>16),0,tail);
            crc = fold_usb(16,1,a,crc,tail);
            crc = fold_usb(16,2,b>>16,crc,tail);
            return fold_usb(16,3,b,crc,tail);
        }
        unsigned can(unsigned i) { return can_step(i); }
    """,
        check=True,
    )
    c = ctypes.CDLL(str(lib))
    c.init()
    return c


def word(bits):
    x = 0
    for b in bits:
        x = (x << 1) | (b & 1)
    return x


def load(s, name, sm=0, **config):
    p = PIO[name]
    c = SMConfig.for_program(p)
    for key, args in config.items():
        getattr(c, "set_" + key)(*args)
    s.host.load_program(p, sm)
    s.host.sm_init(sm, c)


def put(h, sm, n, dest=None):
    h.put(sm, n)
    h.sm_exec(sm, isa.encode_pull())
    if dest is not None:
        h.sm_exec(sm, isa.encode_mov(dest, isa.MOV_OP_NONE, isa.SRC_OSR))


@pytest.mark.parametrize("damage", [None, "token", "crc"])
@pytest.mark.parametrize("variant", [0, 1])
@pytest.mark.parametrize("width", [16, 32])
def test_endpoint(crc, damage, variant, width, monkeypatch):
    if width == 16:
        import copy

        ep = copy.deepcopy(PIO["endpoint"])
        ep.instructions[ep.public["pieces"]] = isa.encode_set(isa.SET_Y, 3)
        ep.instructions[ep.public["middle"]] = isa.encode_set(isa.SET_X, 13) | (1 << 8)
        monkeypatch.setitem(PIO, "endpoint", ep)
    predict = crc.usb if width == 32 else crc.short_usb
    s = Sim()
    h = s.host
    s.pads_in = 2
    load(s, "endpoint", out_pins=(4, 2), in_shift=(False, False, 32), out_shift=(True, True, 32))
    images = dict(v.images())
    token, data, ack = images["setup"], images[f"data{variant}"], images["ack"]
    x, y = word(data[16:48]), word(data[48:80])
    assert predict(x, y) == word(data[80:96])
    for k in range(64):
        a = (x << 32 | y) ^ (1 << k)
        assert predict(a >> 32, a & 0xFFFFFFFF) != word(data[80:96])
    put(h, 0, word(token[:32]), isa.MOVD_Y)
    h.sm_exec(0, isa.encode_out(isa.OUT_NULL, 32))
    put(h, 0, word(data[:16]))
    h.sm_exec(0, isa.encode_set(isa.SET_X, 31))
    h.put(0, predict(x, y))
    h.put(0, sum(a << (2 * i) for i, a in enumerate(ack[:16])))
    h.put(0, 32)
    if damage == "token":
        token[31] ^= 3
    if damage == "crc":
        data[95] ^= 3
    h.set_enabled(1)
    for pair in [2] * 12 + token + [2] * 8 + data:
        s.pads_in = pair
        s.run(4)
    start = len(s.out) - 4
    s.run(140)
    got = [x >> 4 & 3 for x in s.out[start:]]
    if damage:
        assert not any(got)
    else:
        for pos in range(16, 80, width):
            assert h.get(0) & ((1 << width) - 1) == word(data[pos : pos + width])
        i = got.index(1)
        assert 8 <= i <= 30
        assert got[i : i + 76 : 4] == ack


@pytest.mark.parametrize("bad", [False, True])
def test_can(crc, bad):
    s = Sim()
    h = s.host
    s.pads_in = 1
    load(s, "destuff", jmp_pin=(0,))
    load(s, "can_crc", 1, set_pins=(4, 1), in_shift=(False, True, 30), out_shift=(True, False, 32))
    put(h, 1, 97, isa.MOVD_Y)
    put(h, 1, 0)
    h.enable_in_sync(3)
    wire = dict(v.images())["can_bad" if bad else "can_good"]
    read = []
    for level in [1] * 12 + wire:
        s.pads_in = level
        until = len(s.out) + 32
        while len(s.out) < until:
            s.run(1)
            if not s.model.fifo[1].rx_empty:
                address = h.get(1)
                assert address & 0xFFFE0001 == 0x20020000
                index = (address >> 1) & 65535
                read.append(index & 1)
                h.put(1, crc.can(index) * 65537)
    assert read == v.can.unstuff(wire[:-10])
    ack = s.wave(4)[-320:]
    if bad:
        assert not any(ack)
    else:
        assert 32 <= ack.index(1) < 56 and sum(ack) == 32


def test_peer_and_dut_agree(crc):
    out = ctypes.create_string_buffer(72)
    images = dict(v.images())
    for answer, name in enumerate(["ping", "reply"]):
        crc.frame(out, answer)
        assert out.raw == images[name]
    crc.encode.restype = ctypes.c_uint
    assert crc.encode(0x10002D80, 32) == word(images["setup"][:32])
    assert crc.encode(0xC380, 16) == word(images["data0"][:16])
    assert sum(x << (2 * i) for i, x in enumerate(images["ack"][:16])) == 0x569A5999


@pytest.mark.parametrize("pointer", [16, 17, 255])
def test_pointer(pointer):
    s = Sim()
    h = s.host
    s.pads_in = 3
    load(
        s,
        "memory",
        set_pins=(4, 1),
        out_pins=(4, 1),
        sideset_pins=(5,),
        in_shift=(False, False, 32),
        out_shift=(True, False, 32),
    )
    put(h, 0, 0xA0, isa.MOVD_Y)
    labels = PIO["memory"].public
    addr = 0x2000A000
    for w in (labels["prepare"] << 8, addr >> 10, 0xA1, labels["read"] << 8):
        h.put(0, w)
    h.set_enabled(1)

    def send(symbols):
        got = []
        for a in symbols:
            s.pads_in = a
            s.run(40)
            if a & 2:
                got.append(s.out[-1] >> 4 & 3)
        return got

    def byte(b, ack=1):
        return send([p for x in [*(b >> k & 1 for k in reversed(range(8))), ack] for p in (x, 2 | x)])

    send([3, 3, 2])
    assert byte(0xA0) == byte(pointer) == [0] * 8 + [2]
    assert h.get(0) == addr + pointer * 4
    want = [((pointer + i // 8) & 255) ^ 0xB5 for i in range(32)]
    bits = [b >> (7 - i % 8) & 1 for i, b in enumerate(want)]
    h.put(0, sum(x << i for i, x in enumerate(bits)))
    send([1, 3, 2])
    assert byte(0xA1) == [0] * 8 + [2]
    assert [x for i in range(4) for x in byte(255, int(i == 3))[:8]] == bits


@pytest.mark.parametrize("corrupt", [True, False])
def test_ping_template(corrupt):
    s = Sim()
    h = s.host
    load(s, "match", in_shift=(False, False, 32), mov_status=(False, 1))
    raw = dict(v.images())["ping"]
    stream = [byte >> k & 1 for byte in raw for k in range(8)]
    words = [word(stream[k : k + 32]) for k in range(0, len(stream), 32)]
    for w in words[:4]:
        h.put(0, w)
    if corrupt:
        stream[550] ^= 1
    h.set_enabled(1)
    s.run(12)
    for i, b in enumerate(stream):
        s.pads_in = b
        s.run(2)
        s.pads_in = 1 - b
        if i % 32 == 2 and 1 <= i // 32 <= 14:
            h.put(0, words[3 + i // 32])
            s.run(1)
        else:
            s.run(2)
    s.run(384)
    from mimic import regs

    assert not h.bus.read(regs.IRQ) & 32
    s.run(40)
    assert bool(h.bus.read(regs.IRQ) & 32) != corrupt


def test_manchester():
    from mimic import regs

    s = Sim()
    h = s.host
    p = PIO["manchester"]
    h.load_program(p, 0)
    c = SMConfig.for_program(p).set_sideset_pins(4).set_out_shift(True, True, 8)
    h.sm_init(0, c, initial_pc=p.public["start"])
    raw = bytes.fromhex("55 d5 00 ff")
    for b in raw:
        h.put(0, b)
    h.bus.write(regs.IRQ_FORCE, 32)
    h.set_enabled(1)
    s.run(160)
    wave = [(x >> 4) & 3 for x in s.out]
    start = wave.index(1)
    assert wave[start : start + 128 : 2] == [
        p for byte in raw for k in range(8) for p in ((1, 2) if byte >> k & 1 else (2, 1))
    ]
