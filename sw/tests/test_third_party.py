"""PIO programs written by other people, run against a model of their protocol.

The programs come from tools/fetch_third_party.sh (pinned commits); set
PIO_THIRD_PARTY to the directory it filled. Skipped if it is not set.
"""
import os
import pathlib

import pytest

from mimic import isa
from mimic import regs as R
from mimic.asm import assemble

from util import Bench, start

pytestmark = pytest.mark.usefixtures("pico_timing")

THIRD = os.environ.get("PIO_THIRD_PARTY")


def third_party(file, name):
    if not THIRD:
        pytest.skip("PIO_THIRD_PARTY not set")
    return assemble((pathlib.Path(THIRD) / file).read_text())[name]


def parity(v):
    return bin(v).count("1") & 1


class SwdTarget:
    """A Serial Wire Debug target, at the level of the wire protocol: line
    reset, 8-bit requests with parity, turnaround, ACK, 32 data bits and
    parity in either direction. Its four debug-port registers are plain
    read/write words, except address 0, which reads as an ID code."""
    IDCODE = 0x0BC12477

    def __init__(self):
        self.reg = [0, 0, 0, 0]
        self.ones = 0
        self.state = "locked"          # until a line reset
        self.bits = []
        self.out = []                  # bits still to drive, the current one first
        self.driving = None
        self.prev_clk = 0
        self.log = []

    def step(self, clk, host_bit):
        """One clock of the chip. `host_bit` is what the host drives on SWDIO,
        or None when it has released the line. Returns the bit the target
        drives, or None."""
        if clk and not self.prev_clk:
            self.edge(1 if host_bit is None else host_bit, host_bit is not None)
        self.prev_clk = clk
        return self.driving

    def edge(self, bit, host_driving):
        self.ones = self.ones + 1 if (bit and host_driving) else 0
        if self.ones >= 50:                                 # line reset
            self.state, self.bits, self.out, self.driving = "idle", [], [], None
            return
        if self.state == "idle":
            if bit and host_driving:
                self.state, self.bits = "request", [1]
        elif self.state == "request":
            self.bits.append(bit)
            if len(self.bits) == 8:
                start_, apndp, rnw, a2, a3, par, stop, park = self.bits
                if par != (apndp ^ rnw ^ a2 ^ a3) or stop or not park:
                    self.state = "locked"                   # protocol error: no reply
                    self.log.append("bad request")
                    return
                self.rnw, self.addr = rnw, a2 | a3 << 1
                self.state = "turn1"
        elif self.state == "turn1":                         # the host has let go
            ack = [1, 0, 0]                                 # OK, least significant bit first
            if self.rnw:
                value = self.IDCODE if self.addr == 0 else self.reg[self.addr]
                data = [(value >> i) & 1 for i in range(32)]
                self.out = ack + data + [parity(value)]
                self.log.append(("read", self.addr, value))
            else:
                self.out = ack
            self.driving = self.out.pop(0)
            self.state = "reply"
        elif self.state == "reply":
            if self.out:
                self.driving = self.out.pop(0)
            else:
                self.driving = None                         # let go of the line
                self.state, self.bits = ("idle", []) if self.rnw else ("turn2", [])
        elif self.state == "turn2":                         # turnaround before write data
            self.state = "data"
        elif self.state == "data":
            self.bits.append(bit)
            if len(self.bits) == 33:
                value = sum(b << i for i, b in enumerate(self.bits[:32]))
                if self.bits[32] == parity(value):
                    self.reg[self.addr] = value
                    self.log.append(("write", self.addr, value))
                else:
                    self.log.append("bad data parity")
                self.state = "idle"


def test_debug_probe_swd_reads_and_writes_a_target():
    probe_exchange(False)


def test_probe_oen():
    probe_exchange(True)


def probe_exchange(oen):
    """probe.pio of the Raspberry Pi Debug Probe: every TX FIFO word is a
    command (bit count, pin direction, routine address, taken with OUT PC)
    or data. Driven here as probe.c drives it, against a model of an SWD
    target on a pulled-up line."""
    enable, swclk, swdio = 2, 3 if oen else 5, 4
    target = SwdTarget()

    def pads():
        if not b.out:
            return 1 << swdio
        host_drives = (b.oe[-1] >> swdio) & 1
        if oen:
            host_drives = host_drives and not (b.out[-1] >> enable & 1)
        host_bit = (b.out[-1] >> swdio) & 1 if host_drives else None
        t = target.step((b.out[-1] >> swclk) & 1, host_bit)
        line = host_bit if host_drives else (1 if t is None else t)
        return line << swdio

    b = Bench(pads=pads)
    prog = third_party("debugprobe__probe_oen.pio" if oen else "debugprobe__probe.pio", "probe")
    if oen:
        b.host.sm_set_pindirs(0, 3 << enable, 3 << enable)
    b.host.sm_set_pins(0, 1 << swdio, 1 << swdio)
    b.host.sm_set_pindirs(0, 1 << swdio, 1 << swdio)
    start(b, prog, sm=0, pc=prog.public["get_next_cmd"], sideset_pins=(enable if oen else swclk,),
          out_pins=(swdio, 1), set_pins=(swdio, 1), in_pins=(swdio,),
          out_shift=(True, False, 32), in_shift=(True, False, 32), clkdiv_int_frac=(2,))

    def command(bit_count, out_en, routine):                # fmt_probe_command() of probe.c
        return (bit_count - 1) & 0xFF | out_en << 8 | prog.public[routine] << 9

    def write_bits(n, data):
        b.host.put_blocking(0, command(n, 1, "write_cmd"))
        b.host.put_blocking(0, data)

    def read_bits(n):
        b.host.put_blocking(0, command(n, 0, "read_cmd"))
        value = b.host.get_blocking(0)
        return value >> (32 - n) if n < 32 else value

    def turnaround():
        b.host.put_blocking(0, command(1, 0, "turnaround_cmd"))
        b.host.put_blocking(0, 0)

    def request(ap, read, addr):
        a2, a3 = addr & 1, addr >> 1 & 1
        return 1 | ap << 1 | read << 2 | a2 << 3 | a3 << 4 | (ap ^ read ^ a2 ^ a3) << 5 | 1 << 7

    def swd_read(addr, req=None):
        write_bits(8, request(0, 1, addr) if req is None else req)
        ack = read_bits(4) >> 1                             # one turnaround clock, three ACK bits
        if ack != 1:
            return ack, None
        data, par = read_bits(32), read_bits(1)
        turnaround()
        assert par == parity(data)
        return ack, data

    def swd_write(addr, value):
        write_bits(8, request(0, 0, addr))
        ack = read_bits(4) >> 1
        turnaround()
        write_bits(32, value)
        write_bits(1, parity(value))
        return ack

    def line_reset():
        write_bits(32, 0xFFFFFFFF)
        write_bits(24, 0xFFFFFF)
        write_bits(8, 0)                                    # idle clocks

    line_reset()
    assert swd_read(0) == (1, SwdTarget.IDCODE)
    assert swd_write(2, 0xC0FFEE42) == 1
    assert swd_write(1, 0x50000001) == 1
    write_bits(8, 0)
    assert swd_read(2) == (1, 0xC0FFEE42)
    assert swd_read(1) == (1, 0x50000001)
    # a request with wrong parity gets no answer: the pulled-up line reads 111
    assert swd_read(0, req=request(0, 1, 0) ^ 0x20) == (7, None)
    line_reset()
    assert swd_read(0) == (1, SwdTarget.IDCODE)
    assert ("write", 2, 0xC0FFEE42) in target.log and "bad request" in target.log


# ----------------------------------------------------------------- Pico-PIO-USB
def usb_encode(packet):
    """pio_usb_ll_encode_tx_data() of Pico-PIO-USB: NRZI and bit stuffing done
    in software, producing two-bit symbols that the transmit program takes
    with OUT PC (each symbol is the address of the instruction that drives
    that line state)."""
    SE0, K, COMP, J = 0, 1, 2, 3
    symbols, state, stuffing = [], 1, 6
    for byte in packet:
        for bit in range(8):
            if byte >> bit & 1:
                symbols.append(K if state else J)
                stuffing -= 1
            else:
                symbols.append(J if state else K)
                state ^= 1
                stuffing = 6
            if stuffing == 0:
                symbols.append(J if state else K)
                state ^= 1
                stuffing = 6
    symbols += [SE0, COMP, K]
    while len(symbols) % 4:
        symbols.append(K)
    return [symbols[i] << 6 | symbols[i + 1] << 4 | symbols[i + 2] << 2 | symbols[i + 3]
            for i in range(0, len(symbols), 4)]


def usb_crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = crc >> 1 ^ 0xA001 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def usb_line_decode(dp, dm, driven, bit_time):
    """What a USB receiver makes of the wire: finds the first K, samples the
    middle of every bit, undoes NRZI and bit stuffing, and returns the bytes
    up to the end-of-packet together with how long the SE0 lasted."""
    start = next(i for i in range(len(dp)) if driven[i] and not dp[i] and dm[i])
    bits, prev, ones, t = [], 1, 0, start + bit_time // 2          # idle is J
    while dp[t] or dm[t]:                                            # until SE0
        level = dp[t]                                                # J = 1, K = 0 at full speed
        bit = 1 if level == prev else 0
        prev = level
        if ones == 6:
            assert bit == 0, "a stuffed bit must be a transition"
            ones = 0
        else:
            bits.append(bit)
            ones = ones + 1 if bit else 0
        t += bit_time
    se0 = sum(1 for i in range(t - bit_time // 2, len(dp)) if driven[i] and not dp[i] and not dm[i])
    assert len(bits) % 8 == 0
    return [sum(bit << i for i, bit in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)], se0


@pytest.mark.parametrize("reverse,debug", [(False, False), (True, True)])
def test_pico_pio_usb_full_speed_packet_sent_and_received(reverse, debug):
    """Pico-PIO-USB on three machines: its transmitter drives D+ and D-, its
    edge detector and NRZI decoder receive what is on the wire. The receive
    side needs both inputs inverted, which is a GPIO override on an RP2040
    and PAD_IN_INV here; the transmit FIFO is fed bytes, which an RP2040
    replicates across the word and so does the SPI interface.

    A DATA0 packet with a run of ones (so bits get stuffed) is sent; the
    wire is decoded by a separate USB line decoder and the receiver's bytes
    must be the packet."""
    base = 2
    dp, dm = (3, 2) if reverse else (2, 3)
    suffix = "_debug" if debug else ""
    tx_div, bit_time = 2, 8                       # 4 transmitter ticks per bit

    def pads():
        if b.oe and (b.oe[-1] >> base) & 3 == 3:    # the transmitter is driving
            return b.out[-1] & (3 << base)
        return 1 << dp                            # idle: J (the device's pull-up on D+)

    b = Bench(pads=pads)
    tx = third_party("Pico-PIO-USB__usb_tx.pio", "usb_tx_dmdp" if reverse else "usb_tx_dpdm")
    decoder = third_party("Pico-PIO-USB__usb_rx.pio", "usb_nrzi_decoder" + suffix)
    edges = third_party("Pico-PIO-USB__usb_rx.pio", "usb_edge_detector" + suffix)
    b.bus.write(R.PAD_IN_INV, 3 << base)            # gpio_set_inover(..., GPIO_OVERRIDE_INVERT)

    # usb_tx_fs_program_init()
    b.host.sm_set_pins(0, 1 << dp, 3 << base)
    start(b, tx, sm=0, pc=1, out_pins=(base, 2), set_pins=(base, 2), sideset_pins=(base,),
          out_shift=(False, True, 8), fifo_join=("tx",), clkdiv_int_frac=(tx_div,),
          host_width=(8,))
    # usb_rx_fs_program_init(), then pio_usb_bus_prepare_receive()
    start(b, decoder, sm=1, enable=False, sideset_pins=(6,), in_pins=(dp,), jmp_pin=(dp,),
          in_shift=(True, True, 8), fifo_join=("rx",))
    b.host.sm_exec(1, isa.encode_mov(isa.MOV_DST_NAMES.index("osr"), isa.MOV_OP_INVERT,
                                     isa.MOV_SRC_NAMES.index("null")))
    b.host.sm_exec(1, isa.encode_jmp(isa.JMP_ALWAYS, 0))
    b.host.sm_exec(1, isa.encode_set(isa.SET_X, 0))
    # eop_detect_fs_program_init(): twice the transmitter's clock
    start(b, edges, sm=2, enable=False, sideset_pins=(7,), in_pins=(dp,), jmp_pin=(dm,),
          in_shift=(False, False, 8), clkdiv_int_frac=(tx_div // 2,))
    b.host.set_enabled(0b111)
    b.run(10)
    irq = lambda: b.bus.read(R.IRQ)
    assert irq() & 1 << edges.public["IRQ_RX_EOP"]            # the detector is parked
    b.bus.write(R.IRQ, 0xFF)                                   # arm it

    payload = [0xFF, 0xFE, 0x00, 0x7F]
    crc = usb_crc16(payload)
    packet = [0x80, 0xC3] + payload + [crc & 0xFF, crc >> 8]   # SYNC, DATA0, data, CRC16
    fj_lk = tx.public["FJ_LK"] << 11                           # side-set field of the start jump
    b.host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, 4) | fj_lk)
    for byte in usb_encode(packet):
        b.host.put_blocking(0, byte)
    b.run(len(packet) * 8 * bit_time)

    # the wire, judged by the line decoder
    driven = [(oe >> base) & 3 == 3 for oe in b.oe]
    wire, se0 = usb_line_decode(b.wave(dp), b.wave(dm), driven, bit_time)
    assert wire == packet
    assert se0 == 2 * bit_time                                 # end of packet: SE0 for two bits
    assert usb_crc16(wire[2:-2]) == wire[-2] | wire[-1] << 8
    assert not driven[-1]                                      # and the bus is released

    # the receiver
    got = [b.host.get(1) >> 24 for _ in range(b.host.rx_level(1))]
    assert got == packet
    flags = irq()
    assert flags & 1 << edges.public["IRQ_RX_START"]
    assert flags & 1 << edges.public["IRQ_RX_EOP"]
    assert flags & 1 << tx.public["IRQ_TX_EOP"]
    assert not flags & 1 << edges.public["IRQ_RX_BS_ERR"]


@pytest.mark.parametrize("reverse", [False, True])
def test_usb_pre(reverse):
    """USB PRE is SYNC and PID followed by J instead of normal SE0."""
    b = Bench()
    dp, dm = (3, 2) if reverse else (2, 3)
    name = "usb_tx_pre_dmdp" if reverse else "usb_tx_pre_dpdm"
    tx = third_party("Pico-PIO-USB__usb_tx.pio", name)
    b.host.sm_set_pins(0, 1 << dp, 12)
    start(b, tx, pc=1, out_pins=(2, 2), set_pins=(2, 2), sideset_pins=(2,),
          out_shift=(False, True, 8), fifo_join=("tx",), clkdiv_int_frac=(2,), host_width=(8,))
    b.host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, 4) | (1 << (dp - 2 + 11)))
    for byte in usb_encode([0x80, 0x3C]):
        b.host.put_blocking(0, byte)
    b.run(200)
    line = [(v >> dp & 1, v >> dm & 1) for v, oe in zip(b.out, b.oe) if oe & 12 == 12]
    j, k = (1, 0), (0, 1)
    first = line.index(k)
    # SYNC KJKJKJKK. PID 00111100 (LSB first), zero toggles the line.
    expect = [k, j, k, j, k, j, k, k, j, k, k, k, k, k, j, k]
    assert line[first:first + 128] == [pair for pair in expect for _ in range(8)]
    assert line[first + 128:] == [j] * 24
    assert b.oe[-1] & 12 == 0


def test_autobaud():
    """8N1, 0xFF and 0xFE. The low times differ by one bit.
    Subtract to cancel the fixed delay before counting begins."""
    b = Bench()
    b.pads_in = 1
    start(b, third_party("debugprobe__autobaud.pio", "autobaud"), in_pins=(0,), jmp_pin=(0,))
    b.run(20)
    for width in (40, 64):
        durations = []
        for byte in (0xff, 0xfe):
            for bit in [0] + [byte >> k & 1 for k in range(8)] + [1]:
                b.pads_in = bit
                b.run(width)
            durations.append(2 * (~b.host.get(0) & 0xffffffff))
            assert b.host.rx_empty(0)
        assert durations[1] - durations[0] == width


@pytest.mark.parametrize("name,n", [("pwm_one_bit_dither", 1), ("pwm_two_bit_dither", 3)])
def test_audio_dither(name, n):
    """Count high clocks per carrier period, including the dither bits."""
    from util import drive, runs
    b = Bench()
    prog = third_party("pico-extras__audio_pwm.pio", name)
    count = 6
    pattern = (1 << (n * count)) - 1
    words = [high | (127 - high) << 7 | extra << 14 for high, extra in [(23, 0), (51, pattern), (10, 0)]]
    start(b, prog, pc=len(prog.instructions) - 3, enable=False, tx=words,
          out_pins=(2, 1), sideset_pins=(2,), out_shift=(True, False, 14 + n * count))
    drive(b, 0, {2: 0})
    b.host.set_enabled(1)
    b.run(2600)
    wave = b.wave(2)
    assert [t for level, t in runs(wave) if level] == [25] * count + [53 + n] * count + [12] * count
    edges = [i for i in range(1, len(wave)) if wave[i] and not wave[i - 1]]
    assert [y - x for x, y in zip(edges, edges[1:count])] == [135 + n] * (count - 1)


def test_sd_go_idle():
    """SD native mode CMD0 has no response. Read all 48 bits on rising CLK."""
    from util import drive
    clk, cmd = [third_party("pico-extras__sd_card.pio", name) for name in ("sd_clk", "sd_cmd_or_dat")]
    b = Bench()
    start(b, clk, sm=0, enable=False, sideset_pins=(2,), clkdiv_int_frac=(2,))
    drive(b, 0, {2: 0})
    # CMD0 with zero argument and CRC7 0x4a, then return to idle.
    words = [(cmd.public["state_send_bits"] << 16) | 47, 0x40000000, 0x00950000]
    start(b, cmd, sm=1, enable=False, set_pins=(3, 1), out_pins=(3, 1),
          out_shift=(False, True, 32), clkdiv_int_frac=(2,), tx=words)
    b.host.set_enabled(1)
    b.run(320)
    b.host.set_enabled(3)
    b.run(250)
    clock = b.wave(2)
    rises = [i for i in range(1, len(clock)) if clock[i] and not clock[i - 1]]
    assert all(y - x == 4 for x, y in zip(rises, rises[1:]))
    bits = [b.out[i] >> 3 & 1 if b.oe[i] & 8 else 1 for i in rises]
    first = bits.index(0)
    assert first >= 74
    assert bits[first:first + 48] == list(map(int, f"{0x400000000095:048b}"))
    assert bits[first + 48:] == [1] * (len(bits) - first - 48)


def test_video_line():
    """640 visible clocks, 16 front porch, 96 negative sync, 48 back porch."""
    from util import drive
    b = Bench()
    timing, states = [third_party("pico-extras__timing.pio", n)
                      for n in ("video_htiming", "video_htiming_states")]
    # Bit 0 is HSYNC, bit 1 VSYNC inactive, bit 2 display enable.
    line = [(7, 640, 2), (3, 16, 3), (2, 96, 0), (3, 48, 1)]
    words = [pins << 29 | (length - 3) << 16 | states.instructions[i] for pins, length, i in line]
    start(b, timing, enable=False, out_pins=(0, 3), sideset_pins=(3,),
          out_shift=(True, True, 32), fifo_join=("tx",), tx=words * 2)
    drive(b, 0, {i: 0 for i in range(4)})
    b.host.set_enabled(1)
    b.run(3250)
    clock = b.wave(3)
    rising = [i for i in range(1, len(clock)) if clock[i] and not clock[i - 1]]
    pixels = [b.out[i] & 7 for i in rising]
    first = pixels.index(7)
    assert pixels[first:first + 801] == [7] * 640 + [3] * 16 + [2] * 96 + [3] * 48 + [7]
    assert rising[first + 800] - rising[first] == 1600
    assert b.bus.read(R.IRQ) & 0x13 == 3


@pytest.mark.parametrize("variant", ["default", "raw1p_2cycle"])
def test_scanline(variant):
    """Only the low byte of each pixel fits on eight output pads."""
    from util import drive
    prog = third_party("pico-extras__scanvideo.pio", "video_24mhz_composable_" + variant)
    b = Bench()
    pixels = [0x41, 0x82, 0x24, 0x18, 0x55, 0xaa]
    stream = [prog.public["raw_run"], pixels[0], len(pixels) - 3, *pixels[1:],
              prog.public["end_of_scanline_skip_ALIGN"], 0]
    words = [lo | hi << 16 for lo, hi in zip(stream[::2], stream[1::2])]
    start(b, prog, pc=prog.public["entry_point"], enable=False, out_pins=(0, 8),
          out_shift=(True, True, 32), fifo_join=("tx",), tx=words)
    drive(b, 0, dict.fromkeys(range(8), 0))
    b.host.set_enabled(1)
    b.run(20)
    assert b.out[-1] == 0
    b.bus.write(R.IRQ_FORCE, 16)
    b.run(40)
    first = b.out.index(pixels[0])
    assert b.out[first:first + 12] == [p for p in pixels for _ in range(2)]
    assert b.pc[-1][0] == prog.public["entry_point"]
