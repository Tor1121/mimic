"""Runs the programs that need no processor on the FPGA board: the Pico's side.

MicroPython 1.22 or newer. The computer lends its folder with the files of plan.py:

    py -m mpremote connect COM9 mount DIR exec "import requester; requester.main()"

First the Pico loads the chip over SPI (GP16 to GP19). Then it lets go of SPI and is the device on the
other end: GP2 to GP5 are the wires A to D. A PIO machine pulls them low as planned, in steps of
8 ns, and a second one records them all the time. A wire that the Pico lets go is first pushed high for
64 ns, because a pull-up resistor alone is too slow for the shortest times. Then only the resistor holds it.
"""
from array import array
import struct

try:
    import micropython
    viper = micropython.viper
except (ImportError, AttributeError):       # CPython, for the tests
    ptr32 = None

    def viper(f):
        return f

ID = b'CMIM'      # the ID register, as it comes over SPI
FIRST = 2                           # GP2 is wire A
WORDS = 26000                       # room for the longest recording, 102 KB
CHANGES = 4000


@viper
def changes(words: ptr32, count: int, pins: int, found: ptr32, room: int) -> int:
    """Turn `count` recorded words into tick << 4 | levels, one entry per change."""
    full = (1 << pins) - 1
    per = 32 // pins
    n = 0
    level = full
    same = -1                       # all wires high
    for i in range(count):
        w = words[i]
        if w == same:
            continue
        for k in range(per):
            now = (w >> (k * pins)) & full
            if now != level:
                if n == room:
                    return -1
                level = now
                found[n] = ((i * per + k) << 4) | level
                n += 1
        same = 0
        for k in range(per):
            same |= level << (k * pins)
    return n


LOW = 250                           # ticks: the pulses that measure how slowly a wire rises


def pulses(wire):
    """Eight times 2 us low and 8 us let go, without the push."""
    one = [(LOW - 4) << 8 | 1 << wire + 4 | 0xF & ~(1 << wire), (1000 - 4) << 8 | 0xF & ~(1 << wire)]
    return array("I", [996 << 8 | 0xF] + 8 * one)


def rise(found, n, wire):
    """The mean time in ns by which a pulse is longer on the wire than the Pico pulled it."""
    total = pulse = down = 0
    for i in range(n):
        if not (found[i] >> wire) & 1:
            down = found[i] >> 4
        else:
            total += (found[i] >> 4) - down - LOW
            pulse += 1
    if n != 16 or pulse != 8:
        raise RuntimeError("wire %s does not follow the Pico: %d changes" % ("ABCD"[wire], n))
    return total * 8 // pulse


def load(spi, csn, f):
    """One part of a .load file: raw SPI transactions."""
    for _ in range(struct.unpack("<I", f.read(4))[0]):
        tx = f.read(struct.unpack("<H", f.read(2))[0])
        csn(0)
        spi.write(tx)
        csn(1)


class Wires:
    dma = None

    def __init__(self):
        self.memory = array("I", bytes(4 * WORDS))          # first, while the heap is in one piece
        self.found = array("I", bytes(4 * CHANGES))

    def begin(self, width):         # not `pins`: that name belongs to the PIO programs below
        import machine
        import rp2
        self.width, self.rp2, self.machine = width, rp2, machine
        base = machine.Pin(FIRST)

        @rp2.asm_pio(out_init=(rp2.PIO.IN_LOW,) * 4,
                     out_shiftdir=rp2.PIO.SHIFT_RIGHT, autopull=True, pull_thresh=32, fifo_join=rp2.PIO.JOIN_TX)
        def play():
            wrap_target()
            out(pins, 4)
            out(pindirs, 4)
            out(x, 24)
            label("hold")
            jmp(x_dec, "hold")
            wrap()

        @rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_RIGHT, autopush=True, push_thresh=32, fifo_join=rp2.PIO.JOIN_RX)
        def listen1():
            in_(pins, 1)

        @rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_RIGHT, autopush=True, push_thresh=32, fifo_join=rp2.PIO.JOIN_RX)
        def listen2():
            in_(pins, 2)

        @rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_RIGHT, autopush=True, push_thresh=32, fifo_join=rp2.PIO.JOIN_RX)
        def listen4():
            in_(pins, 4)
        self.player, self.listener = play, {1: listen1, 2: listen2, 4: listen4}[width]
        for i in range(4):
            machine.Pin(FIRST + i, machine.Pin.IN, None)
        self.base = base
        rp2.PIO(0).remove_program()
        self.dma = self.dma or (rp2.DMA(), rp2.DMA())

    def exchange(self, plan, count):
        """Play one request and record `count` words. Returns the changes."""
        rp2, mem32 = self.rp2, self.machine.mem32
        if count > WORDS:
            raise ValueError("the recording is too long")
        out = rp2.StateMachine(0, self.player, freq=125000000, out_base=self.base)
        ear = rp2.StateMachine(1, self.listener, freq=125000000, in_base=self.base)
        feed, take = self.dma
        # PIO0: TXF0 at 0x50200010, RXF1 at 0x50200024. DREQ 0 is TX of machine 0, DREQ 5 RX of machine 1.
        take.config(read=0x50200024, write=self.memory, count=count, trigger=True,
                    ctrl=take.pack_ctrl(inc_read=False, treq_sel=5))
        feed.config(read=plan, write=0x50200010, count=len(plan), trigger=True,
                    ctrl=feed.pack_ctrl(inc_write=False, treq_sel=0))
        mem32[0x50200000] = mem32[0x50200000] | 3           # both machines start on the same clock
        while take.active():
            pass
        out.active(0)
        ear.active(0)
        for i in range(4):
            self.machine.Pin(FIRST + i, self.machine.Pin.IN, None)
        n = changes(self.memory, count, self.width, self.found, len(self.found))
        if n < 0:
            raise ValueError("too many changes")
        return n


def identity(spi, csn):
    """The register that says "CMIM". The first byte that comes back is the status."""
    rx = bytearray(5)
    csn(0)
    spi.write_readinto(b"\x0e" + bytes(4), rx)     # a read of register 14
    csn(1)
    return bytes(rx[1:])


def one(wires, number, runs=(1, 2, 3, 4, 5), folder="/remote"):
    from machine import Pin, SPI
    csn = Pin(17, Pin.OUT, value=1)
    spi = SPI(0, baudrate=1000000, polarity=0, phase=0, sck=Pin(18), mosi=Pin(19), miso=Pin(16))
    if identity(spi, csn) != ID:
        raise RuntimeError("The chip does not answer: check the image and the SPI wires")
    with open("%s/%02d.%d.play" % (folder, number, runs[0]), "rb") as f:
        pins, = struct.unpack("<I", f.read(4))
    wires.begin(pins)
    times = []
    for wire in range(pins):                                # before the chip is loaded: it only listens
        n = wires.exchange(pulses(wire), 12000 * pins // 32)
        times.append(rise(wires.found, n, wire))
    with open("%s/%02d.rise" % (folder, number), "w") as g:
        g.write(" ".join(str(t) for t in times))
    print("%02d: the wires rise in" % number, times, "ns")
    if max(times) > 60:
        raise RuntimeError("Too slow. Take a smaller pull-up resistor or shorter wires")
    for turn, run in enumerate(runs):
        with open("%s/%02d.load" % (folder, number), "rb") as f:
            if turn:                                        # skip the first part, load the one after clear()
                for _ in range(struct.unpack("<I", f.read(4))[0]):
                    f.read(struct.unpack("<H", f.read(2))[0])
            load(spi, csn, f)
        with open("%s/%02d.%d.play" % (folder, number, run), "rb") as f:
            f.read(4)
            with open("%s/%02d.%d.rec" % (folder, number, run), "wb") as g:
                for _ in range(40):
                    n, count = struct.unpack("<II", f.read(8))
                    found = wires.exchange(array("I", f.read(4 * n)), count)
                    g.write(struct.pack("<I", found))
                    g.write(memoryview(wires.found)[:found])
        print("%02d run %d recorded" % (number, run))


def main(numbers=(1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12)):
    import machine
    machine.freq(125000000)
    wires = Wires()
    for number in numbers:
        input("Press and release KEY0 on the board, then Enter for number %02d: " % number)
        one(wires, number)
    print("done")
