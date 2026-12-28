"""The rest of Raspberry Pi's pico-examples PIO programs, unmodified.

Same rules as test_official_examples.py: the `.pio` file is assembled as it
is, the state machine is configured the way the example's own C code does it,
and what happens at the pins is judged by a checker that knows the protocol
but not the program. With these, every program in pico-examples/pio runs.
"""
import pytest

from mimic import isa
from mimic import regs as R

from util import Bench, drive, official, runs, start

pytestmark = pytest.mark.usefixtures("pico_timing")


def rising(clock, data):
    """Samples of `data` at the rising edges of `clock` (two per-cycle lists)."""
    return [d for prev, now, d in zip(clock, clock[1:], data[1:]) if not prev and now]


# ------------------------------------------------------------------ NEC infrared
def test_nec_infrared_remote_through_a_demodulating_receiver():
    """ir_nec uses three machines: one makes 21-cycle bursts of carrier each
    time IRQ 7 is raised, one raises it in the NEC frame pattern, one decodes
    what an IR receiver module outputs. The receiver module is modelled here:
    its output is low while it has seen carrier in the last few clocks."""
    led, rx = 4, 9
    seen = {"last_high": -100, "t": 0}

    def pads():
        seen["t"] += 1
        if b.out and (b.out[-1] >> led) & 1:
            seen["last_high"] = seen["t"]
        return 0 if seen["t"] - seen["last_high"] < 8 else 1 << rx

    b = Bench(pads=pads)
    path = "ir_nec/nec_transmit_library/"
    # one burst is 21 carrier cycles of 4 ticks; the frame timer ticks twice
    # per burst and the receiver ten times
    start(b, official(path + "nec_carrier_burst.pio", "nec_carrier_burst"), sm=0, enable=False,
          set_pins=(led, 1))
    b.host.sm_set_pindirs(0, 1 << led, 1 << led)
    start(b, official(path + "nec_carrier_control.pio", "nec_carrier_control"), sm=1, enable=False,
          out_shift=(True, False, 32), fifo_join=("tx",), clkdiv_int_frac=(43,))
    start(b, official("ir_nec/nec_receive_library/nec_receive.pio", "nec_receive"), sm=2,
          enable=False, in_shift=(True, True, 32), fifo_join=("rx",), in_pins=(rx,),
          jmp_pin=(rx,), clkdiv_int_frac=(8, 154))
    b.host.set_enabled(0b111)

    def frame(address, data):                 # nec_encode_frame() of the example
        return address | (address ^ 0xFF) << 8 | data << 16 | (data ^ 0xFF) << 24

    for address, data in ((0x55, 0xAD), (0x00, 0xFF)):
        b.host.put(1, frame(address, data))
        b.run(86 * 140)                       # 9 ms + 4.5 ms + 32 bits + margin, in bursts
        assert b.host.get(2) == frame(address, data)
    # the carrier itself: bursts of exactly 21 pulses
    wave = b.wave(led)
    gaps = [n for v, n in runs(wave) if v == 0 and n > 8]
    assert len(gaps) > 60
    assert set(n for v, n in runs(wave) if v == 1) == {1}


# ---------------------------------------------------------------------- one-wire
class OneWireDevice:
    """A one-wire slave on an open-drain line: answers a reset with a presence
    pulse, receives `n_rx` command bytes, then sends `reply`."""

    def __init__(self, reply, n_rx=2):
        self.reply_bits = [(byte >> i) & 1 for byte in reply for i in range(8)]
        self.n_rx = n_rx
        self.rx_bits = []
        self.low_until = 0         # the device holds the line low until then
        self.t = 0
        self.fall = None           # time of the last falling edge made by the master
        self.low_since = None
        self.prev_master_low = False
        self.present = False

    @property
    def received(self):
        bits = self.rx_bits
        return [sum(bit << i for i, bit in enumerate(bits[k:k + 8])) for k in range(0, len(bits) - 7, 8)]

    def step(self, master_low):
        """Advance one clock; returns True while the device pulls the line low."""
        self.t += 1
        if master_low and not self.prev_master_low:
            self.low_since = self.fall = self.t
            if self.present and len(self.rx_bits) >= 8 * self.n_rx and self.reply_bits:
                if self.reply_bits.pop(0) == 0:
                    self.low_until = self.t + 30          # a 0: hold the line for 30
        if not master_low and self.prev_master_low:
            if self.t - self.low_since >= 480:            # that was a reset pulse
                self.present, self.rx_bits = True, []
                self.presence_at = self.t + 30
                self.fall = None
        if self.present and getattr(self, "presence_at", None) == self.t:
            self.low_until = self.t + 100
            self.presence_at = None
        if self.present and self.fall is not None and self.t == self.fall + 30 \
                and len(self.rx_bits) < 8 * self.n_rx and self.t - self.low_since < 480:
            self.rx_bits.append(0 if master_low else 1)   # sample a written bit
        self.prev_master_low = master_low
        return self.t < self.low_until


def test_onewire_reset_write_and_read():
    """onewire.pio, driven like ow_reset(), ow_send() and ow_read() of the
    example: one tick is a microsecond, the pin is open drain through side-set
    on the pin direction."""
    pin = 3
    dev = OneWireDevice(reply=[0x91, 0x01, 0x4B, 0x46])

    def pads():
        master_low = bool(b.oe and (b.oe[-1] >> pin) & 1 and not (b.out[-1] >> pin) & 1)
        device_low = dev.step(master_low)
        return 0 if (master_low or device_low) else 1 << pin

    b = Bench(pads=pads)
    prog = official("onewire/onewire_library/onewire_library.pio", "onewire")
    b.host.sm_set_pins(0, 0, 1 << pin)                      # drive low when direction is out
    start(b, prog, sm=0, pc=prog.public["fetch_bit"], in_shift=(True, True, 8),
          out_shift=(True, True, 8), in_pins=(pin,), sideset_pins=(pin,))

    # ow_reset(): jump to reset_bus with the pin released, then read the pin
    b.host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, prog.public["reset_bus"]))
    b.run(1200)
    assert b.host.get(0) & 1 == 0                           # presence: something answered

    for byte in (0xCC, 0xBE):                               # skip ROM, read scratchpad
        b.host.put(0, byte)
        b.run(8 * 75)
        b.host.get(0)                                       # every slot also shifts a bit in
    assert dev.received == [0xCC, 0xBE]

    got = []
    for _ in range(4):                                      # ow_read(): write ones, read back
        b.host.put(0, 0xFF)
        b.run(8 * 75)
        got.append(b.host.get(0) >> 24)
    assert got == [0x91, 0x01, 0x4B, 0x46]


# ------------------------------------------------------------------------- HUB75
def test_hub75_row_select_and_output_enable_pulse():
    row_base, latch = 8, 13                                 # 5 row pins; latch, then output enable
    b = Bench()
    prog = official("hub75/hub75.pio", "hub75_row")
    drive(b, 0, {p: 0 for p in range(row_base, row_base + 5)})
    drive(b, 0, {latch: 0, latch + 1: 0})
    start(b, prog, sm=0, out_pins=(row_base, 5), sideset_pins=(latch,),
          out_shift=(True, True, 32))
    seq = [(19, 37), (2, 0), (31, 200)]                     # (row, pulse length - 1)
    for row, width in seq:
        b.host.put(0, row | width << 5)
    b.run(3 * 20 + 37 + 0 + 200 + 60)
    ctl = [(v >> latch) & 3 for v in b.out]
    rows = [(v >> row_base) & 31 for v in b.out]
    # latch high for 8 ticks (side 0x2), latch and blanking for 8 (0x3), then
    # the panel is lit (0x0) for the pulse length. The very first latch span
    # is longer: the program waited there for its first word.
    expect = []
    for row, width in seq:
        expect += [(2, 8), (3, 8), (0, width + 1)]
    spans = runs(ctl)
    assert spans[0][0] == 2 and spans[0][1] >= 8
    assert spans[1:len(expect)] == expect[1:]
    assert [r for r, _ in runs(rows)][:2] == [19, 2]


def test_hub75_pixel_data_with_the_bit_plane_patched_into_the_program():
    """hub75_data_rgb888 sends one bit of each colour of two pixels per clock.
    Which bit is chosen by overwriting two instructions of the running
    program (hub75_data_rgb888_set_shift in the example): on PIO a write to
    instruction memory, here a write to this machine's memory."""
    rgb, clk = 0, 6
    prog = official("hub75/hub75.pio", "hub75_data_rgb888")
    pixels = [(0x80FF01, 0x0180FF), (0x123456, 0xFEDCBA), (0x000000, 0xFFFFFF), (0x0F0F0F, 0xF0F0F0)]

    def plane_bits(word, plane):
        return [(word >> (8 * k + plane)) & 1 for k in range(3)]

    for plane in (0, 3, 7):
        b = Bench()
        drive(b, 0, {p: 0 for p in range(rgb, rgb + 6)})
        drive(b, 0, {clk: 0})
        start(b, prog, sm=0, enable=False, out_pins=(rgb, 6), sideset_pins=(clk,),
              out_shift=(True, True, 24), in_shift=(False, False, 32), fifo_join=("tx",))
        instr = isa.encode_pull(False, True) if plane == 0 else isa.encode_out(isa.OUT_NULL, plane)
        for label in ("shift0", "shift1"):
            b.bus.write(R.IMEM_PTR, (1 << 0) << R.IMEM_PTR_MASK_LSB | prog.public[label])
            b.bus.write(R.IMEM_DATA, instr)
        b.host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, prog.public["entry_point"]))
        b.host.set_enabled(1)
        for upper, lower in pixels + [(0, 0)]:               # a dummy pair clocks the last one
            b.host.put_blocking(0, upper)                     # out, as the example sends
            b.host.put_blocking(0, lower)
        b.run(len(pixels) * 20 + 50)
        wave = [v & 0x3F for v in b.out]
        # the six data pins take a new value on the instruction that ends
        # each pixel pair, while the clock is high; a panel takes them on the
        # next rising edge of the clock
        expect = []
        for upper, lower in pixels:
            bits = plane_bits(upper, plane) + plane_bits(lower, plane)
            expect.append(sum(bit << i for i, bit in enumerate(bits)))
        assert rising(b.wave(clk), wave)[1:len(pixels) + 1] == expect


# ---------------------------------------------------------------- APA102, RGB555
def test_apa102_rgb555_frames():
    """apa102_rgb555 unpacks two 15-bit pixels from each FIFO word and clocks
    out a 32-bit LED frame for each, rotating the ISR to shift it out. The
    frame checked here is what the instructions produce: the brightness byte
    held in Y, then red, green and blue, each as three zero bits and five
    bits of colour."""
    clk, dat = 5, 4
    b = Bench()
    prog = official("apa102/apa102.pio", "apa102_rgb555")
    drive(b, 0, {clk: 0, dat: 0})
    start(b, prog, sm=0, enable=False, set_pins=(clk, 1), out_pins=(dat, 1),
          out_shift=(True, False, 32), in_shift=(True, False, 32))
    brightness = 0b10110
    y = int(f"{brightness:05b}"[::-1], 2) << 3 | 0b111      # as the program's header asks
    b.host.put(0, y)
    b.host.sm_exec(0, isa.encode_pull(False, True))
    b.host.sm_exec(0, isa.encode_out(isa.OUT_Y, 32))
    b.host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, prog.public["pixel_out"]))
    px = [(31, 0, 0), (0, 31, 0), (0, 0, 31), (21, 10, 5)]  # r, g, b
    for (r0, g0, b0), (r1, g1, b1) in zip(px[0::2], px[1::2]):
        b.host.put(0, (r0 << 10 | g0 << 5 | b0) | (r1 << 10 | g1 << 5 | b1) << 16)
    b.host.set_enabled(1)
    b.run(len(px) * (32 * 17 + 30) + 60)
    bits = rising(b.wave(clk), b.wave(dat))
    frames = [int("".join(map(str, bits[i:i + 32])), 2) for i in range(0, len(px) * 32, 32)]
    assert frames == [y << 24 | r << 16 | g << 8 | bl for r, g, bl in px]


# ------------------------------------------------- quadrature with sub-step timing
def test_quadrature_encoder_substep_counts_both_ways():
    """quadrature_encoder_substep fills all 32 words, is a jump table at
    origin 0, and uses MOV PC with the FIFO status. It reports (time, steps)
    pairs; the steps must follow the encoder exactly in both directions."""
    a_pin = 2
    b = Bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF)
    prog = official("quadrature_encoder_substep/quadrature_encoder_substep.pio",
                    "quadrature_encoder_substep")
    gray = [0b00, 0b01, 0b11, 0b10]
    position = 0
    b.pads_in = gray[position] << a_pin
    start(b, prog, sm=0, enable=False, pc=0, in_pins=(a_pin,), in_shift=(False, True, 32),
          out_shift=(True, False, 32), mov_status=(True, 2))
    # quadrature_encoder_substep_program_init(): seed OSR with the inverted pin
    # state and Y with the position that state stands for
    pin_state = gray[position]
    b.host.sm_exec(0, isa.encode_set(isa.SET_Y, ~pin_state & 31))
    b.host.sm_exec(0, isa.encode_mov(isa.MOV_DST_NAMES.index("osr"), isa.MOV_OP_NONE,
                                     isa.MOV_SRC_NAMES.index("y")))
    b.host.sm_exec(0, isa.encode_set(isa.SET_Y, {0: 0, 1: 3, 2: 1, 3: 2}[pin_state]))
    b.host.set_enabled(1)

    def steps():                              # quadrature_encoder_substep_get_counts()
        b.run(60)
        value = None
        for _ in range((b.host.rx_level(0) >> 1) + 1):
            b.host.get_blocking(0)            # time since the last step: not checked
            value = b.host.get_blocking(0)
        return value - (1 << 32) if value >> 31 else value

    base = steps()
    readings = []
    for move in (+17, -40, +3, -1, +64):
        for _ in range(abs(move)):
            position += 1 if move > 0 else -1
            b.pads_in = gray[position % 4] << a_pin
            b.run(25)
        readings.append(steps() - base)
    sign = 1 if readings[0] > 0 else -1
    assert [sign * r for r in readings] == [17, -23, -20, -21, 43]
