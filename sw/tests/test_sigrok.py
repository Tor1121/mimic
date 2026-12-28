"""A decoder nobody here wrote reads the chip's waveforms.

Every other test of a protocol in this directory uses a decoder or a model
of the other device written for this project, from the specification. The
weak point of that is plain: the same reading of the specification could be
wrong on both sides. Here the waveforms go to sigrok's protocol decoders
(libsigrokdecode), which were written by other people for captures from
real hardware.

Each test runs a scenario that another test file already has (so the
scenario is checked there by this project's own means too), takes what was
on the pins, and compares what sigrok makes of it with what was sent.

Skipped where `sigrok-cli` is not installed. The automatic tests on GitHub
install it."""
import random

import pytest

import sigrok
from mimic.sim import Sim
from sigrok import decode, pack

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")


@pytest.fixture
def bench(monkeypatch):
    """Lets a scenario from another test file run and hands back its bench,
    with what the pads were given at every clock in `seen_in`."""
    made = []
    init = Sim.__init__

    def spy(self, *args, **kwargs):
        init(self, *args, **kwargs)
        self.seen_in = []
        step = self.model.step

        def record(pads_in, *a, **k):
            self.seen_in.append(pads_in)
            return step(pads_in, *a, **k)
        self.model.step = record
        made.append(self)
    monkeypatch.setattr(Sim, "__init__", spy)
    return lambda: made[-1]


def given(b, pin):
    """The level a pad was given, clock by clock: for a wire somebody else
    drives, or an open-drain wire, this is the wire."""
    return [(v >> pin) & 1 for v in b.seen_in]


def numbers(lines, prefix="", base=16):
    return [int(x[len(prefix):], base) for x in lines if x.startswith(prefix)]


# ---- UART, SPI, I2C -----------------------------------------------------------
@pytest.mark.usefixtures("pico_timing")
def test_uart(bench):
    """Raspberry Pi's uart_tx: 16 clocks a bit."""
    import test_official_examples as t
    t.test_uart_tx_to_uart_rx("uart_rx")
    wave = bench().wave(t.PIN)
    wave = wave[wave.index(1):]                 # (the pad is low until the set-up has made it an output)
    out = decode(wave, 1_600_000, "uart:rx=0:baudrate=100000", "uart=rx-data:rx-warnings", channels=1)
    assert out == ["00", "FF", "55", "AA", "31", "80", "01"]


@pytest.mark.parametrize("name,cpha", [("spi_cpha0", 0), ("spi_cpha1", 1)])
@pytest.mark.usefixtures("pico_timing")
def test_spi_controller(bench, name, cpha):
    import test_official_examples as t
    t.test_spi(name, 4)
    b = bench()
    out = decode(pack(b.wave(t.CLK), b.wave(t.PIN)), 1_000_000, "spi:clk=0:mosi=1:cpha=%d" % cpha, "spi=mosi-data")
    assert out == ["A5", "00", "FF", "3C", "81"]


@pytest.mark.parametrize("name,cpha", [("spi_cpha0_cs", 0), ("spi_cpha1_cs", 1)])
@pytest.mark.usefixtures("pico_timing")
def test_spi_controller_with_chip_select(bench, name, cpha):
    """With chip select given to the decoder, it takes bits only while the
    chip is selected."""
    import test_official_examples as t
    t.test_spi_with_chip_select(name)
    b = bench()
    mosi, sck, cs = 2, 4, 5
    start = len(b.out) - 4 * 60 - 10            # (before it, the set-up pulses chip select as it does on a Pico)
    waves = [w[start:] for w in (b.wave(sck), b.wave(mosi), b.wave(cs))]
    out = decode(pack(*waves), 1_000_000, "spi:clk=0:mosi=1:cs=2:cpha=%d" % cpha, "spi=mosi-data", channels=3, idle=4, lead=4)
    assert out == ["96", "00", "FF", "5A"]


def test_spi_target(bench):
    """The chip as the target: what it answers on MISO, as an SPI analyser
    on the four wires sees it."""
    import test_spi_target as t
    t.test_bytes_both_ways()
    b = bench()
    wires = pack(given(b, t.SCK), given(b, t.MOSI), b.line(t.MISO), given(b, t.CS))
    mosi = decode(wires, 1_000_000, "spi:clk=0:mosi=1:miso=2:cs=3", "spi=mosi-data", channels=4, idle=8, lead=4)
    miso = decode(wires, 1_000_000, "spi:clk=0:mosi=1:miso=2:cs=3", "spi=miso-data", channels=4, idle=8, lead=4)
    assert mosi == ["12", "34", "AB", "CD"]
    assert miso == ["81", "00", "FF", "5A"]


def i2c_events(lines):
    keep = ("Start", "Stop", "ACK", "NACK", "Address", "Data")
    return [x for x in lines if x.startswith(keep)]


@pytest.mark.usefixtures("pico_timing")
def test_i2c_controller(bench):
    """Raspberry Pi's i2c.pio against a modelled target."""
    import test_i2c as t
    t.test_write_then_read_back()
    b = bench()
    out = i2c_events(decode(pack(b.line(t.SCL), b.line(t.SDA)), 1_000_000, "i2c:scl=0:sda=1", channels=2, idle=3, lead=10))
    assert out == ["Start", "Address write: 50", "ACK", "Data write: 10", "ACK", "Data write: DE", "ACK",
                   "Data write: AD", "ACK", "Data write: BE", "ACK", "Stop",
                   "Start", "Address write: 50", "ACK", "Data write: 11", "ACK", "Stop",
                   "Start", "Address read: 50", "ACK", "Data read: AD", "ACK", "Data read: BE", "NACK", "Stop"]


@pytest.mark.usefixtures("pico_timing")
def test_i2c_target(bench):
    """The chip as the target: its acknowledgements and the byte it sends."""
    import test_i2c_target as t
    t.test_what_the_wires_carried()
    b = bench()
    out = i2c_events(decode(pack(given(b, t.T_SCL), given(b, t.T_SDA)), 1_000_000, "i2c:scl=0:sda=1", channels=2, idle=3, lead=10))
    assert out == ["Start", "Address write: 3A", "ACK", "Data write: 10", "ACK", "Data write: 20", "ACK", "Stop",
                   "Start", "Address read: 3A", "ACK", "Data read: 5A", "NACK", "Stop"]


def test_i2c_clone():
    """The chip in a device's place (sw/examples/i2c_clone.pio), holding the
    clock while the host looks up each byte: sigrok reads the same transfer
    as from the device itself."""
    import test_i2c_clone as t
    script = t.SCRIPT[:2]
    first, heard, _ = t.listen(script=script)
    second, _, _ = t.clone(t.learn(heard)[t.ADDR], script=script)
    out = [i2c_events(decode(pack(b.scl, b.sda), 40_000_000, "i2c:scl=0:sda=1", channels=2, idle=3, lead=10))
           for b in (first, second)]
    assert out[0] == ["Start", "Address write: 50", "ACK", "Data write: 00", "ACK",
                      "Start repeat", "Address read: 50", "ACK", "Data read: DE", "ACK", "Data read: AD", "ACK",
                      "Data read: BE", "ACK", "Data read: EF", "NACK", "Stop"]
    assert out[1] == out[0]


# ---- LED strips, 1-Wire, infrared, PWM ----------------------------------------
@pytest.mark.usefixtures("pico_timing")
def test_ws2812(bench):
    """A tick is two clocks and a bit ten ticks; at 16 million clocks a
    second that is the strip's 1.25 microseconds. sigrok prints red, green,
    blue; the strip is sent green, red, blue."""
    import test_official_examples as t
    t.test_ws2812()
    wave = bench().wave(t.PIN) + [0] * 1000      # the line rests low; the decoder prints the last LED at the reset
    out = decode(wave, 16_000_000, "rgb_led_ws281x:din=0", "rgb_led_ws281x=rgb", channels=1, lead=20)
    grb = [0x00FF00, 0x123456, 0xA5C3E1, 0x000001, 0xFFFFFF]
    assert out == ["#%02x%02x%02x" % (w >> 8 & 0xFF, w >> 16, w & 0xFF) for w in grb]


@pytest.mark.usefixtures("pico_timing")
def test_apa102(bench):
    """APA102 strips are SPI with 32-bit frames."""
    import test_official_examples as t
    t.test_apa102_mini()
    b = bench()
    out = decode(pack(b.wave(t.CLK), b.wave(t.PIN)), 1_000_000, "spi:clk=0:mosi=1:wordsize=32", "spi=mosi-data")
    assert numbers(out) == [0x00000000, 0xE5123456, 0xFFFFFFFF]


@pytest.mark.usefixtures("pico_timing")
def test_onewire(bench):
    """A tick is a microsecond. The link layer finds reset, presence and
    bits; the network layer on top of it names the command."""
    import test_official_examples_more as t
    t.test_onewire_reset_write_and_read()
    out = decode(bench().line(3), 1_000_000, "onewire_link:owr=0,onewire_network", channels=1, idle=1, lead=10)
    assert [x for x in out if not x.startswith("Bit")] == [
        "Reset", "Presence: true", "Reset/presence: true", "ROM command: 0xcc 'Skip ROM'",
        "Data: 0xbe", "Data: 0x91", "Data: 0x01", "Data: 0x4b", "Data: 0x46"]


@pytest.mark.usefixtures("pico_timing")
def test_infrared_nec(bench):
    """What the IR receiver module puts out when the three NEC programs
    send. A burst is 21 carrier cycles of four clocks, and NEC's burst is
    562.5 microseconds: 149,333 clocks a second."""
    import test_official_examples_more as t
    t.test_nec_infrared_remote_through_a_demodulating_receiver()
    out = decode(given(bench(), 9), 149_333, "ir_nec:ir=0", "ir_nec=fields:warnings", channels=1, idle=1, lead=50)
    assert out == ["Leader code", "Address: 0x55", "Address#: 0xAA", "Command: 0xAD", "Command#: 0x52",
                   "Leader code", "Address: 0x00", "Address#: 0xFF", "Command: 0xFF", "Command#: 0x00"]


@pytest.mark.parametrize("period,level", [(20, 5), (9, 9), (30, 1)])
@pytest.mark.usefixtures("pico_timing")
def test_pwm(bench, period, level):
    import test_official_examples as t
    t.test_pwm(period, level)
    out = decode(bench().wave(t.PIN), 1_000_000, "pwm:data=0", "pwm=duty-cycle", channels=1)
    duty = {round(float(x.rstrip("%"))) for x in out[1:-1]}
    assert duty == {round(100 * (3 * level + 2) / (3 * period + 6))}


# ---- debug ports ----------------------------------------------------------------
def test_jtag(bench):
    """The project's JTAG controller walking a modelled TAP: sigrok follows
    the TAP's states from TMS and prints what went through the registers."""
    import test_own_protocols as t
    t.test_jtag_idcode_and_registers()
    b = bench()
    wires = pack(b.wave(t.TDI), b.wave(t.TMS), given(b, t.TDO), b.wave(t.TCK))
    spec = "jtag:tdi=0:tms=1:tdo=2:tck=3"
    tdi = decode(wires, 1_000_000, spec, "jtag=bitstring-tdi", channels=4)
    tdo = decode(wires, 1_000_000, spec, "jtag=bitstring-tdo", channels=4)

    def value(line):
        return line.split(": ")[0][:2], int(line.split("(")[1].split(")")[0], 16), int(line.split(", ")[1].split()[0])
    assert [value(x) for x in tdi] == [("DR", 0, 32), ("IR", 2, 4), ("DR", 0xA5, 8), ("DR", 0x3C, 8), ("IR", 0xF, 4), ("DR", 0x59, 8)]
    assert [value(x) for x in tdo] == [("DR", 0x4BA00477, 32), ("IR", 0b0101, 4), ("DR", 0x00, 8), ("DR", 0xA5, 8),
                                       ("IR", 0b0101, 4), ("DR", 0x59 << 1 & 0xFF, 8)]


@pytest.mark.usefixtures("pico_timing")
def test_swd(bench):
    """The Raspberry Pi Debug Probe's program against a modelled target.
    sigrok names the registers; the fourth request has a wrong parity bit
    on purpose and gets no reply."""
    import test_third_party as t
    t.test_debug_probe_swd_reads_and_writes_a_target()
    b = bench()
    out = decode(pack(b.wave(5), b.line(4)), 1_000_000, "swd:swclk=0:swdio=1", channels=2, idle=2, lead=4)
    assert out == ["LINERESET", "IDCODE", "OK", "0x0bc12477",
                   "W SELECT", "OK", "0xc0ffee42", "W CTRL/STAT", "OK", "0x50000001",
                   "RESEND", "OK", "0xc0ffee42", "R CTRL/STAT", "OK", "0x50000001",
                   "IDCODE", "NOREPLY", "LINERESET", "IDCODE", "OK", "0x0bc12477"]


# ---- DMX512 -----------------------------------------------------------------------
def test_dmx512(bench):
    """sigrok's DMX512 decoder (0.5.3) finds the break, the mark after it
    and the start code. It takes any quiet stretch of 88 microseconds for a
    break, so the recording given to it begins just before the real one;
    and it loses its place on slots that follow each other with no pause,
    which the standard allows and this transmitter does. The slots are
    therefore read with sigrok's UART decoder (DMX512 is a UART at 250,000
    baud), which also shows each break."""
    import test_dmx as t
    t.test_frame_timing_and_contents()
    wave = bench().line(t.PIN)
    first = wave.index(0)
    out = decode(wave[first - 20:], 1_000_000, "dmx512:dmx=0", "dmx512=name:data", channels=1)
    assert out[:4] == ["Break", "MAB", "Start code", "0 / 0x0"]
    rng = random.Random(1)
    a = [rng.randrange(256) for _ in range(24)]
    out = decode(wave, 1_000_000, "uart:rx=0:baudrate=250000", "uart=rx-data:rx-warnings", channels=1, idle=1, lead=40)
    brk = ["00", "Frame error"]                 # how a UART sees a break: a zero byte with no stop bit
    assert out == brk + ["%02X" % v for v in [0] + a] + brk + ["%02X" % v for v in [0x17, 0, 255, 0x55, 0xAA]]


# ---- CAN ----------------------------------------------------------------------------
def can_frames(lines):
    """[(identifier, data bytes, CRC, acknowledged)] from sigrok's fields."""
    out = []
    for x in lines:
        if x.startswith("Identifier:"):
            out.append([int(x.split()[1]), [], None, None])
        elif x.startswith("Data byte"):
            out[-1][1].append(int(x.split(": ")[1], 16))
        elif x.startswith("CRC-15 sequence"):
            out[-1][2] = int(x.split(": ")[1], 16)
        elif x.startswith("ACK slot"):
            out[-1][3] = x.endswith("ACK") and not x.endswith("NACK")
    return [(i, bytes(d), c, a) for i, d, c, a in out]


@pytest.mark.parametrize("seed", [0, 1])
def test_can_frames_sent(bench, seed):
    """The chip sends, another node acknowledges. sigrok removes the stuff
    bits the chip put in and finds identifier, length, data and CRC in
    their places. (Its one warning is about a test frame: identifier 0x7FF
    is not allowed on a real bus.)"""
    import test_can as t
    from mimic import peers_can
    t.test_frames_sent_are_heard_and_acknowledged(seed)
    out = decode(given(bench(), t.RXD), 24_000_000, "can:can_rx=0:nominal_bitrate=1000000", "can=fields:warnings",
                 channels=1, idle=1, lead=400)
    sent = [(0, b""), (0x7FF, bytes([0xFF] * 8)), (0x555, bytes(8)), (0x0F0, b"\x00\x00\x00\x1f")] + t.frames(seed, 6)
    got = can_frames(out)
    assert [(i, d) for i, d, _, _ in got] == sent
    assert all(acked for _, _, _, acked in got)
    assert [c for _, _, c, _ in got] == [peers_can.crc15(peers_can.fields(i, d)) for i, d in sent]
    warnings = [x for x in out if not x.startswith(("Start", "Identifier", "Reserved", "Remote", "Data", "CRC", "ACK", "End"))]
    assert set(warnings) <= {"Identifier bits 10..4 must not be all recessive"}, warnings


def test_can_frames_received_are_acknowledged(bench):
    """Another node sends; the chip checks the CRC as the frame arrives and
    pulls the ACK slot low. On the bus sigrok sees every frame acknowledged."""
    import test_can as t
    t.test_frames_are_received_and_acknowledged(0)
    out = decode(given(bench(), t.RXD), 24_000_000, "can:can_rx=0:nominal_bitrate=1000000", "can=fields", channels=1, idle=1, lead=400)
    got = can_frames(out)
    assert len(got) == 12 and all(acked for _, _, _, acked in got)


# ---- USB ----------------------------------------------------------------------------
def test_usb_enumeration(bench):
    """A modelled computer enumerates the low-speed device. sigrok's USB
    decoders (signalling, then packets) read the pair of wires: every packet
    is well formed, with a good CRC, and the device's answers carry its
    descriptor."""
    import test_usb_device as t
    t.test_a_host_enumerates_the_device(0.0, 640)
    b = bench()
    wires = pack(given(b, t.DP), given(b, t.DM))
    spec = "usb_signalling:dp=0:dm=1:signalling=low-speed,usb_packet"
    packets = decode(wires, 24_000_000, spec, "usb_packet=packet", channels=2, idle=2, lead=100)
    fields = decode(wires, 24_000_000, spec, "usb_packet=fields", channels=2, idle=2, lead=100)
    kinds = [p.split()[0] for p in packets]
    assert set(kinds) == {"SETUP", "IN", "OUT", "DATA0", "DATA1", "ACK", "STALL"}
    assert not [f for f in fields if "error" in f.lower()]
    assert sum(f.startswith("CRC16") for f in fields) == kinds.count("DATA0") + kinds.count("DATA1")
    # The device's first answer: the first eight bytes of its device descriptor.
    first_in = packets.index("IN ADDR 0 EP 0")
    assert packets[first_in + 1] == "DATA1 [ 12 01 10 01 FF 00 00 08 ]" and packets[first_in + 2] == "ACK"
    # After SET_ADDRESS the computer talks to address 44 and the device answers there.
    assert "SETUP ADDR 44 EP 0" in packets
    sent_by_device = [packets[k + 1] for k, p in enumerate(packets[:-1]) if p.startswith("IN ADDR 44")]
    assert any(p.startswith("DATA") for p in sent_by_device) and "STALL" in packets


# ---- audio, from pico-extras (compared only with the emulator elsewhere) -------------
@pytest.mark.usefixtures("pico_timing")
@pytest.mark.parametrize("name", ["audio_i2s", "audio_i2s_swapped"])
def test_i2s(name):
    """audio_i2s from pico-extras, set up as its own comments say: sixteen
    bits a sample, two samples a word. sigrok's I2S decoder returns every
    sample in order (it starts at the first change of word select, so the
    very first sample is not shown)."""
    import test_third_party as t
    from util import Bench, drive, start
    data, bclk, lrclk = 2, 3, 4
    if name.endswith("_swapped"):
        bclk, lrclk = lrclk, bclk
    b = Bench()
    prog = t.third_party("pico-extras__audio_i2s.pio", name)
    start(b, prog, enable=False, pc=prog.public["entry_point"], out_pins=(data, 1), sideset_pins=(min(bclk, lrclk),),
          out_shift=(False, True, 32), clkdiv_int_frac=(2,))
    drive(b, 0, {data: 0, bclk: 0, lrclk: 0})
    words = [0x12345678, 0xFFFF0000, 0x8001A5C3, 0x00007FFF, 0xDEADBEEF]
    for w in words[:4]:
        b.host.put(0, w)
    b.host.set_enabled(1)
    b.run(60)
    b.host.put(0, words[4])
    b.run(5 * 32 * 4 + 100)
    out = decode(pack(b.wave(bclk), b.wave(lrclk), b.wave(data)), 1_000_000, "i2s:sck=0:ws=1:sd=2", channels=3)
    samples = [s for w in words for s in (w >> 16, w & 0xFFFF)]
    got = numbers([x.split(": ")[1] for x in out if "channel" in x])
    assert got[:len(samples) - 1] == samples[1:]
    sides = [x.split()[0] for x in out if "channel" in x]
    assert all(a != b for a, b in zip(sides, sides[1:]))            # left and right in turn


# ---- the chip's own logic analyser ---------------------------------------------------
def test_a_recording_made_by_the_chip_itself():
    """Machine 3 sends UART; machine 0 records the line with the logic
    analyser program; sigrok decodes the chip's own recording."""
    from mimic import regs as R
    from mimic.drivers.logic_analyser import LogicAnalyser
    from util import Bench, example, start
    b = Bench()
    b.bus.write(R.SYSCFG, 1)
    start(b, example("uart_tx"), 3, out_pins=(4, 1), sideset_pins=(4,), out_shift=(True, False, 32), clkdiv_int_frac=(2,))
    b.host.sm_set_pindirs(3, 1 << 4, 1 << 4)
    b.run(100)
    la = LogicAnalyser(b.host, 4, 1, relays=1)
    la.arm("falling", 4)
    for byte in b"\xa5Mi":
        b.host.put(3, byte)
    while not la.done():
        b.run(10)
    out = decode(la.read(), 1_600_000, "uart:rx=0:baudrate=100000", "uart=rx-data", channels=1, idle=1, lead=40)
    assert out == ["A5", "4D", "69"]


def spdif_levels(frames):
    """The line levels of S/PDIF frames, two per bit time (IEC 60958):
    each subframe is a preamble (B at the start of a block of 192 frames, M
    for the other left samples, W for the right ones), 24 bits of sample
    with the least significant first, then validity, user data, channel
    status and a parity bit that makes the number of ones even. A bit is
    coded biphase-mark: the level changes at the start of every bit, and
    once more in the middle of a 1."""
    preambles = {"B": "11101000", "M": "11100010", "W": "11100100"}     # after a low level; inverted after a high one
    level, out = 0, []
    for n, pair in enumerate(frames):
        for side, sample in enumerate(pair):
            which = "W" if side else "B" if n % 192 == 0 else "M"
            out += [int(c) ^ level for c in preambles[which]]
            level = out[-1]
            bits = [(sample >> k) & 1 for k in range(24)] + [0, 0, 0]
            bits.append(sum(bits) & 1)
            for bit in bits:
                level ^= 1
                out.append(level)
                level ^= bit
                out.append(level)
    return out


@pytest.mark.usefixtures("pico_timing")
def test_spdif():
    """audio_spdif from pico-extras only turns ones into changes of level;
    the frames are made by the host. Here they are made from the standard,
    sent through the program, and read back by sigrok's S/PDIF decoder."""
    import test_third_party as t
    from mimic import isa
    from util import Bench, start
    pin = 6
    rng = random.Random(7)
    frames = [(rng.randrange(1 << 24), rng.randrange(1 << 24)) for _ in range(12)]
    levels = spdif_levels(frames)
    changes = [a ^ b for a, b in zip([0] + levels, levels)]
    words = [sum(bit << k for k, bit in enumerate(changes[i:i + 32])) for i in range(0, len(changes), 32)]
    b = Bench()
    prog = t.third_party("pico-extras__audio_spdif.pio", "audio_spdif")
    start(b, prog, enable=False, pc=prog.public["output_low"], sideset_pins=(pin,), out_shift=(True, True, 32))
    b.host.sm_set_pins(0, 0, 1 << pin)
    b.host.sm_set_pindirs(0, 1 << pin, 1 << pin)
    b.host.set_enabled(1)
    for w in words:
        b.host.put_blocking(0, w)
    b.run(200)
    wave = b.wave(pin)
    # sigrok's decoder (0.5.3) measures its first pulse from the start of
    # the recording, as if a pulse began there. So the recording given to it
    # starts one half bit time (two clocks) before the edge that begins the
    # first short pulse, which makes that first measurement a true width.
    # The subframe this cuts into is not decoded; all the others must be.
    cut = next(i for i in range(2, len(wave) - 2)
               if wave[i - 2] == wave[i - 1] != wave[i] == wave[i + 1] != wave[i + 2])
    out = decode(wave[cut - 2:], 1_000_000, "spdif:data=0", "spdif=samples", channels=1, repeat=4)
    got = numbers([x.split()[-1] for x in out if x.startswith("Audio")])
    flat = [s for pair in frames for s in pair]
    assert len(got) >= len(flat) - 2 and got == flat[1:1 + len(got)], (got[:4], flat[:6])
