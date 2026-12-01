"""Protocol programs written for this project (sw/examples), each against a
device model that knows the protocol and not the program."""
from mimic import regs as R
from mimic.drivers.jtag import JtagMaster

from util import Bench, example, start

# ------------------------------------------------------------------- PS/2
DATA, CLOCK = 2, 3
BIT = 40                     # clock cycles per PS/2 bit


class Ps2Device:
    """Drives a queue of frames onto the data and clock lines."""

    def __init__(self):
        self.levels = []     # (data, clock) per chip clock cycle, consumed in order

    def idle(self, cycles):
        self.levels += [(1, 1)] * cycles

    def frame(self, byte, bits=11, parity_error=False):
        """Queue a frame; `bits` < 11 abandons it part way."""
        parity = (bin(byte).count("1") + 1 + parity_error) & 1          # odd parity
        frame = [0] + [(byte >> i) & 1 for i in range(8)] + [parity, 1]
        for b in frame[:bits]:
            self.levels += [(b, 1)] * (BIT // 2) + [(b, 0)] * (BIT // 2)
        self.levels += [(1, 1)] * BIT

    def pads(self):
        d, c = self.levels.pop(0) if self.levels else (1, 1)
        return (d << DATA) | (c << CLOCK)


def ps2_bench(watchdog):
    dev = Ps2Device()
    b = Bench(pads=dev.pads)
    prog = example("ps2_rx")
    cfg = dict(in_pins=(DATA,), in_shift=(True, True, 10))
    if watchdog:
        cfg["watchdog"] = (prog.public["resync"], 7)        # 128 ticks: about 3 bit times
    start(b, prog, pc=1, **cfg)
    return b, dev


def ps2_read(b):
    out = []
    while not b.host.rx_empty(0):
        w = b.host.get(0) >> 22
        byte, parity, stop = w & 0xFF, w >> 8 & 1, w >> 9 & 1
        out.append(byte if stop and (bin(byte).count("1") + parity) & 1 else None)
    return out


def test_ps2_frames():
    b, dev = ps2_bench(watchdog=False)
    sent = [0x1C, 0xF0, 0x00, 0xFF, 0x5A]
    dev.idle(50)
    got = []
    for byte in sent:
        dev.frame(byte)
        b.run(len(dev.levels))
        got += ps2_read(b)
    assert got == sent
    dev.frame(0x77, parity_error=True)
    b.run(len(dev.levels))
    assert ps2_read(b) == [None]                  # the host's parity check rejects it


def test_ps2_abandoned_frame_with_and_without_watchdog():
    """A frame that stops after five bits. Plain PIO is left out of step and
    garbles what follows; with the watchdog the next frame is received intact."""
    results = {}
    for watchdog in (False, True):
        b, dev = ps2_bench(watchdog)
        dev.idle(50)
        dev.frame(0xAB, bits=5)
        dev.idle(400)
        dev.frame(0x1C)
        dev.frame(0x32)
        b.run(len(dev.levels) + 50)
        results[watchdog] = ps2_read(b)
    assert results[True] == [0x1C, 0x32]
    assert results[False] != [0x1C, 0x32]


# ------------------------------------------------------------------- JTAG
TDI, TMS, TDO, TCK = 0, 1, 2, 3        # pads 0..3; TDO is driven by the model below


class Tap:
    """An IEEE 1149.1 TAP: 4-bit IR, IDCODE, BYPASS and one 8-bit user register."""
    IDCODE, USER, BYPASS = 0b0001, 0b0010, 0b1111
    NEXT = {  # state: (next if TMS=0, next if TMS=1)
        "TLR": ("RTI", "TLR"), "RTI": ("RTI", "SelDR"),
        "SelDR": ("CapDR", "SelIR"), "CapDR": ("ShDR", "Ex1DR"), "ShDR": ("ShDR", "Ex1DR"),
        "Ex1DR": ("PauDR", "UpdDR"), "PauDR": ("PauDR", "Ex2DR"), "Ex2DR": ("ShDR", "UpdDR"),
        "UpdDR": ("RTI", "SelDR"),
        "SelIR": ("CapIR", "TLR"), "CapIR": ("ShIR", "Ex1IR"), "ShIR": ("ShIR", "Ex1IR"),
        "Ex1IR": ("PauIR", "UpdIR"), "PauIR": ("PauIR", "Ex2IR"), "Ex2IR": ("ShIR", "UpdIR"),
        "UpdIR": ("RTI", "SelDR"),
    }

    def __init__(self, idcode):
        self.idcode = idcode
        self.state = "ShDR"                 # an arbitrary state: the master must reset us
        self.ir = self.BYPASS
        self.user = 0
        self.sr, self.len = 0, 1
        self.tdo = 0
        self.tck = 0

    def step(self, tck, tms, tdi):
        if tck and not self.tck:
            self._rise(tms, tdi)
        elif self.tck and not tck:
            self.tdo = self.sr & 1          # TDO changes on the falling edge
        self.tck = tck

    def _rise(self, tms, tdi):
        s = self.state
        if s == "CapIR":
            self.sr, self.len = 0b0101, 4
        elif s == "CapDR":
            self.sr, self.len = {self.IDCODE: (self.idcode, 32),
                                 self.USER: (self.user, 8)}.get(self.ir, (0, 1))
        elif s in ("ShIR", "ShDR"):
            self.sr = (self.sr >> 1) | (tdi << (self.len - 1))
        elif s == "UpdIR":
            self.ir = self.sr
        elif s == "UpdDR" and self.ir == self.USER:
            self.user = self.sr
        self.state = self.NEXT[s][tms]
        if self.state == "TLR":
            self.ir = self.IDCODE


def jtag_bench():
    tap = Tap(0x4BA00477)
    b = Bench()

    def pads():
        out = b.model.pads_out
        tap.step(out >> TCK & 1, out >> TMS & 1, out >> TDI & 1)
        return tap.tdo << TDO
    b.bus.pads = pads
    b.bus.write(R.INPUT_SYNC_BYPASS, 1 << TDO)
    jtag = JtagMaster(b.host, 0, example("jtag"), TDI, TDO, TCK, clkdiv=2)
    return b, tap, jtag


def test_jtag_idcode_and_registers():
    b, tap, jtag = jtag_bench()
    jtag.reset()
    assert tap.state == "RTI"
    assert jtag.shift_dr(0, 32) == 0x4BA00477           # IDCODE is selected after reset
    assert jtag.shift_ir(Tap.USER, 4) == 0b0101         # the mandatory capture pattern
    assert tap.ir == Tap.USER
    assert jtag.shift_dr(0xA5, 8) == 0x00
    assert tap.user == 0xA5
    assert jtag.shift_dr(0x3C, 8) == 0xA5
    jtag.shift_ir(Tap.BYPASS, 4)
    assert jtag.shift_dr(0b1011001, 8) == 0b1011001 << 1 & 0xFF   # one bit of delay
    assert tap.state == "RTI"
