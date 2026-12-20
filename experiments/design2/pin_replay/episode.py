"""Exercise a recorded interval of a pin test using only physical SPI commands."""

from struct import Struct

from mimic import regs as R
from mimic.spi import SpiBus
from mimic.store import MimicStore

# verif/replay/replay.cpp layout. The first eight pads have output enables,
# the other outputs have fixed directions, and bit 11 carries the host reply.
WORD = Struct("<HHBBIHB3x")
DATA_PINS = 0xf7ff
HOST = 0x0700
IDLE = 0x0100


class Unsupported(ValueError):
    pass


def packet(tx, wide):
    # Mode zero. Present the data four chip clocks before SCK rises.
    for index, byte in enumerate(tx):
        width = 4 if wide and index else 1
        for i in reversed(range(0, 8, width)):
            mosi = ((byte >> i) & ((1 << width) - 1)) << 10
            yield from [mosi] * 4
            yield from [mosi | 0x0200] * 4


def commands(raw):
    sent = []

    def send(tx, wide=False):
        sent.append((tx, wide))
        return bytes(len(tx))

    spi = SpiBus(send, xfer_nibble=lambda t: send(t, True))
    for i, (pads, mid, flags, reg, data, out, oe) in enumerate(WORD.iter_unpack(raw)):
        if not flags & 6:
            continue
        if flags & 2:
            if reg == R.SYSCFG and data & ~(1 | 4 | 16):
                raise Unsupported("nonstandard host pins")
            spi.write(reg, data)
        else:
            spi.read(reg)
        (tx, wide), = sent
        sent.clear()
        yield tx, wide, pads, i
        if flags & 2 and reg == R.CTRL and data & 15:
            return
    raise Unsupported("no enable")


def serial(raw, gap=0, lend=False):
    # Use the SPI command order from the test. Before the first enable
    # the host has time to load one register at a time. Pass all those
    # extra clocks to the model too, including reads and the CS gaps.
    ops = list(commands(raw))
    first = ops[-1][-1]
    count = 0
    filtered = True
    for j, (tx, wide, pads, _) in enumerate(ops):
        write = tx[0] & 128
        addr = tx[0] & 127
        if write:
            # A narrow data word repeats to fill the internal 32-bit bus.
            action = ("w", addr, int.from_bytes(tx[1:] * (4 // (len(tx) - 1)), "little"))
        else:
            action = ("r", addr)
        cmd = list(packet(tx, wide))
        # Without the spike filter the host strobe comes one clock sooner.
        at = (len(cmd) if write else 9 * 8) - int(not filtered)
        if write and addr == R.SYSCFG:
            filtered = not (action[2] & (1 << R.SYSCFG_HOSTFILT_OFF_LSB))
        last = j == len(ops) - 1
        if last:
            cmd = cmd[:at]
        else:
            cmd.extend([IDLE] * (8 + (gap if j == len(ops) - 2 else 0)))
        # The synchroniser, filter and write strobe take four clocks from
        # the last SCK rise to the write. A read acts four clocks after
        # the first data bit. The final write starts the recorded interval.
        for i, pins in enumerate(cmd):
            value = (pads & ~(0x3f00 if wide else HOST)) | pins
            yield value, (value if not count else previous), action if i == at else None, None
            count += 1
            previous = value

    inactive = edges = 0
    for i, (pads, mid, flags, reg, data, out, oe) in enumerate(WORD.iter_unpack(raw[WORD.size * first:])):
        if i and flags & 6:
            break
        # On a few tests a program takes back the three host inputs.
        # Count every possible SCK rise, even one coincident with CS
        # going high. With at most one such rise between four-clock
        # deselections there is no way to send a register command.
        if lend:
            if pads & 0x0200 and not (previous & 0x0200):
                edges += 1
                if edges > 1:
                    raise Unsupported("too many clock transitions on shared pins")
            inactive = inactive + 1 if pads & IDLE else 0
            if inactive >= 4:
                edges = 0
            value = pads
        else:
            value = (pads & ~HOST) | IDLE
        middle = (mid & ~HOST) | (previous & HOST) if flags & 1 else previous
        yield value, middle, None if i else action, (out & DATA_PINS, oe)
        previous = value


def phase_gap(raw, limit=1024):
    """Align the free-running dividers before starting any machine."""
    target = MimicStore()
    for pads, mid, flags, addr, data, _, _ in WORD.iter_unpack(raw):
        if flags & 2 and addr == R.CTRL and data & 15:
            break
        op = ("w", addr, data) if flags & 2 else (("r", addr) if flags & 4 else None)
        target.step(pads, op, mid if flags & 1 else None)
    actual = MimicStore()
    for pads, mid, action, want in serial(raw):
        if want is not None:
            break
        actual.step(pads, action, mid)
    mask = action[2] & ~(action[2] >> R.CTRL_CLKDIV_RESTART_LSB) & 15

    def state(chip):
        return [(sm.div_cnt, sm.div_frac) for i, sm in enumerate(chip.sm) if mask & (1 << i)]

    expected = state(target)
    for extra in range(limit + 1):
        if state(actual) == expected:
            return extra
        actual.step(pads)
    raise Unsupported("cannot align the starting phase with a short wait")



def exercise(raw, emit=None, gap=0, lend=False):
    model = MimicStore()
    n = measured = changed = directions = driving = 0
    last = None
    for value, mid, access, want in serial(raw, gap, lend):
        model.step(value, access, mid)
        n += 1
        if want is not None:
            got = model.pads_out & DATA_PINS, model.pads_oe
            if got != want:
                raise Unsupported(f"timing changes behaviour at sample {measured + 1}: {got} versus {want}")
            active = want[0] & (0xf700 | want[1])
            driving |= want[1]
            if last:
                changed += active != last[0]
                directions += want[1] != last[1]
            last = (active, want[1])
            measured += 1
        if emit:
            emit(value, mid, want)
    if not changed and not directions:
        raise Unsupported("no observable activity")
    return dict(clocks=n, measured=measured, changes=changed, directions=directions, enables=driving)
