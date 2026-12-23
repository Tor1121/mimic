"""On-wire reply windows for docs/what-each-addition-buys.md.

The host arms a receiver, then stays off the bus until the reply is over.
Run with -p recorder to check the same traces in Verilog.
"""
import re

import pytest

from mimic import peers_can as can, peers_usb as usb, regs as R
from mimic.asm import assemble, assemble_one
from mimic.drivers.can import CanRx
from mimic.drivers.usb_device import UsbDevice, token_word
from mimic.host import SMConfig
from mimic.sim import Sim
from mimic.store import STREAM_RX, STREAM_LOOK_LSB
import test_can as bus
from test_usb_device import ADDR, REQUEST
from util import EXAMPLES, start

HZ = 48_000_000
CAN_BIT = HZ // 1_000_000
USB_BIT = HZ // 1_500_000
USB_MIN, USB_MAX = 2 * USB_BIT, 13 * USB_BIT // 2
USB_PROGRAMS = assemble((EXAMPLES / "usb_device.pio").read_text())
MODES = ("both", "no CRC", "no coder")

TX, RX = bus.TXD, bus.RXD

# Alongside can_rx, compute CRC-15 from the wire. The state is in the
# low 15 bits of ISR. Look up the bottom eight and top seven result bits
# separately. Each address has the old top bit, the incoming bit, seven
# bits of state and a low/high selector. No entry depends on the frame.
CAN_CHECK = """
.program check
    wait 0 pin 0 [31]
    nop [31]
.wrap_target
again:
    set x, 0 [20]
    jmp x-- stuffed
    in pins, 1
    mov osr, isr
    out x, 1
    out y, 14
    out isr, 1
    in x, 1
    mov x, isr
    in y, 7
    in null, 1
    push
    mov isr, x
    mov osr, y
    out null, 7
    in osr, 7
    in status, 1          ; always one with the threshold above FIFO depth
    push
    pull
    mov y, osr
    pull
    mov isr, osr
    in y, 8
    mov x, isr
    irq clear 2
    jmp !x good
    jmp again
good:
    irq set 2
.wrap
stuffed:
    in pins, 1 [24]
    jmp again
"""


def crc_table():
    for addr in range(1024):
        feedback = (addr >> 9) ^ (addr >> 8 & 1)
        part = addr >> 1 & 127
        mask = 0x4599 if feedback else 0
        yield part ^ (mask >> 8) if addr & 1 else (part << 1) ^ (mask & 255)


# At 24 ticks/bit, X counts bits through the delimiter. Y counts the
# remaining repeats. A fifth equal bit inserts an extra turn for the
# opposite level, which is the start of the new run.
CAN_RAW = """
.program raw
    pull
    out x, 32
    set pins, 1
    wait 0 pin 0 [3]
    set y, 4
low:
    jmp pin change_high
    jmp bit_zero [1]
change_low:
    set y, 4
bit_zero:
    in pins, 1 [10]
    jmp x-- zero_more
    jmp done
zero_more:
    jmp y-- low [8]
    set y, 3
    jmp high [22]
high:
    jmp pin same
    jmp change_low
same:
    jmp bit_one [1]
change_high:
    set y, 4 [1]
bit_one:
    in pins, 1 [10]
    jmp x-- one_more
    jmp done
one_more:
    jmp y-- high [8]
    set y, 3
    jmp low [22]
done:
    push
    wait 1 gpio 24
    mov pindirs, !null [23]
    mov pindirs, null
park:
    jmp park
"""


def arm_can(b, mode, size):
    h = b.host
    if mode == "both":
        return CanRx(h, 0, bus.PROGS["can_rx"], TX, RX, HZ, 1e6)
    if mode == "no CRC":
        h.coder_config(nrzi=False, stuff=4, idle=0, levels=True)
        h.store_write(0, list(crc_table()))
        h.bus.write(STREAM_RX, (1 << 31) | (1 << STREAM_LOOK_LSB) | (1 << 28))
        start(b, CAN_CHECK, 1, in_pins=(RX,), in_shift=(False, False, 32),
              out_shift=(True, False, 32), mov_status=(False, 15), coder=(), enable=False)
        # Use the checker's IRQ in place of CRC_OK on the delimiter.
        # With CRC detached, the program's side-set controls have no effect.
        p = bus.PROGS["can_rx"]
        start(b, p, in_pins=(RX,), set_pins=(TX, 1), jmp_pin=(R.VPIN_IRQ_LSB + 2,),
              sideset_pins=(R.VPIN_CRC_EN,), in_shift=(False, True, 32),
              out_shift=(True, False, 32), mov_status=(False, 0), status_irq=(6,),
              clkdiv=(6,), edgesync=(), coder=(), watchdog=(p.public["idle"], 6), enable=False)
        h.enable_in_sync(3)
    else:
        h.crc_config(0, 15, 0x4599, residue=0x4599)
        start(b, CAN_RAW, tx=(19 + size * 8 + 15,), in_pins=(RX,), jmp_pin=(RX,),
              out_pins=(TX, 1), set_pins=(R.VPIN_CRC_EN, 1), crc=(),
              clkdiv=(2,), in_shift=(False, True, 32))


def check_units(b, mode):
    mask = b.bus.read(R.CTRL) & 15
    controls = [b.bus.read(R.sm_reg(i, R.SM_EXTCTRL)) for i in range(4) if mask >> i & 1]
    assert any(c & 1 << R.EXTCTRL_CRC_LSB for c in controls) == (mode != "no CRC")
    assert any(c & 1 << R.EXTCTRL_CODER_LSB for c in controls) == (mode != "no coder")
    return 4 - len(controls)


def run_can(mode, phase, ident, payload, bad=False):
    peer = can.Node(CAN_BIT)
    wire = bus.Bus(peer)
    b = wire.sim
    rx = arm_can(b, mode, len(payload))
    free = check_units(b, mode)
    b.run(12 * CAN_BIT + phase)
    frame = (can.frame_bad_crc if bad else can.frame)(ident, payload)
    peer.send_levels(frame)
    t = len(wire.seen)
    b.run((len(frame) + 2) * CAN_BIT)
    seen = wire.seen[t:]
    assert seen[0][1] == 0
    driven = [i for i, (ours, _) in enumerate(seen) if not ours]
    slot = (len(frame) - 9) * CAN_BIT
    if rx:
        assert rx.frames() == ([] if bad else [(ident, payload, False)])
    elif not bad:
        # Recover the payload from what the machine actually pushed.
        body = can.fields(ident, payload)
        bits = body + can.msb_first(can.crc15(body), 15) + [1]
        if mode == "no CRC":
            assert b.host.get(0) == int("".join(map(str, bits[1:19])), 2)
            bits = bits[19:]
        expected = [int("".join(map(str, bits[i:i + 32])), 2) for i in range(0, len(bits), 32)]
        if len(bits) % 32 == 0:
            expected.append(0)
        assert b.host.rx_level(0) == len(expected)
        assert [b.host.get(0) for _ in expected] == expected
    if bad:
        assert not driven and peer.acked == [False]
        return
    assert driven and peer.acked == [True], (mode, phase, slot, driven[:2])
    assert driven == list(range(driven[0], driven[-1] + 1))
    # Node.clock uses the level seen one clock before its 75% sample.
    last = slot + int(peer.s * CAN_BIT) - 1
    assert last - slot == 35
    assert slot <= driven[0] <= last <= driven[-1] < last + CAN_BIT
    return driven[0] - slot, last - driven[0], free


# USB SETUP, DATA0, ACK. At this address the token occupies exactly
# 32 wire bits. Compare the entire token, including its CRC5. Trigger
# reception only after the token's end, and time the ACK from the end
# of the data packet (both lines low, then idle again).
USB_FRONT = """
.program setup
.side_set 1 opt
    pull
    mov y, osr
    wait 1 pin 0 [2]
    set x, 31
token:
    in pins, 1 [6]
    jmp x-- token
    mov x, isr
    jmp x!=y park
    wait 1 gpio 26
    in pins, 1
    wait 0 gpio 26
    irq set 0
    {capture}
    wait 0 gpio 26 [7]
    {verdict}
    pull side 0
    set x, 15
    set pindirs, 3
ack:
    out pins, 1 [6]
    jmp x-- ack
    set pins, 0 [7]
    nop [7]
    set pins, 2 [7]
    set pindirs, 0
park:
    jmp park
"""

# As in usb_data, ignore sync and PID, then push full words. When
# the hardware CRC is available the same machine can do all three jobs.
CAPTURE = """
    wait 1 pin 0 [1]
    set x, 15
header:
    in pins, 1 [6]
    jmp x-- header
    mov isr, null side {check}
copy:
    in pins, 1 [5]
    push iffull
    jmp pin copy
"""

# A second machine computes CRC-16 while SM0 receives. It changes
# programs during the known DATA0 prefix and again at end of packet.
# At bit 11 the level is high, just as at bit 13. Prime the coder there
# so the two samples after the page load see the two final PID ones.
USB_START = """
.program begin_check
    wait 1 gpio 16
    wait 1 pin 0 [9]
    set x, 10
lead:
    jmp x-- lead [31]
    in pins, 1
    set pins, 1
"""

# The CRC occupies the upper half of ISR. The new bit enters at the top.
# If it differs from the old top bit, complement the groups selected
# by 0x8005 as we shift. Both paths take 32 clocks including the branch
# to the next bit. A held counting jump means the coder owes a stuff bit.
USB_CHECK = """
.program check
    in pins, 1 [31]
    in pins, 1 [28]
    mov isr, !null
again:
    set x, 0
    jmp x-- stuffed
    in pins, 1
    mov osr, isr
    out null, 15
    out isr, 15
    out x, 1
    out y, 1
    mov osr, isr
    jmp x!=y flip
    mov isr, null
    in osr, 15
    jmp next_bit [9]
flip:
    mov isr, !null
    in osr, 1
    out null, 1
    mov isr, !isr
    in osr, 1
    out null, 1
    mov isr, !isr
    in osr, 12
    out null, 12
    mov isr, !isr
    in osr, 1
    mov isr, !isr
next_bit:
    jmp pin again [9]
    set pins, 2
stuffed:
    in pins, 1 [18]
    jmp next_bit
"""

USB_COMPARE = """
.program compare
    mov osr, isr
    out null, 16
    out y, 16
    pull
    mov x, osr
    jmp x!=y park
    irq set 2
park:
    jmp park
"""


# Without the coder a single machine can still do the job. Compare
# the levels of the token, use the gap to load a decoder, and turn
# round during the next page load. WAIT has taken the first sync bit,
# leaving 31 bits to compare without tripping autopush at 32.
RAW_TOKEN = """
    pull
    mov y, osr
    wait 1 pin 0 [7]
    set x, 30 [2]
token:
    in pins, 1 [6]
    jmp x-- token
    mov x, isr
    jmp x!=y park
    wait 1 gpio 26
    set pins, 1
park:
    jmp park
"""

# DATA0 ends high with two consecutive ones. A change means zero,
# the same level means one. After the sixth one skip a bit time and
# change the remembered level. IN from constants still feeds the CRC.
RAW_DATA = """
    pull
    out y, 32
    mov osr, !null
    wait 1 pin 0 [1]
    set x, 15
header:
    jmp x-- header [7]
    mov isr, null side 1
    set x, 3
high:
    jmp pin high_one
    in null, 1
    set x, 5
to_low:
    jmp y-- low [4]
    jmp done
high_one:
    in osr, 1
    jmp x-- to_high
    set x, 5 [6]
    jmp to_low
low:
    jmp pin rising
    in osr, 1
    jmp x-- to_low
    set x, 5 [6]
    jmp to_high
rising:
    in null, 1
    set x, 5
to_high:
    jmp y-- high [4]
done:
    wait 1 gpio 24
    wait 1 gpio 26
    set pins, 2 side 0
"""

RAW_ACK = """
    wait 0 gpio 26
    pull
    set x, 15
    mov pindirs, !null
ack:
    out pins, 2 [6]
    jmp x-- ack
    mov pins, null [7]
    set y, 2 [7]
    mov pins, y [7]
    mov pindirs, null
park:
    jmp park
"""


def paged(h, sm, programs):
    initial, middle, last = programs
    h.load_program(initial, sm)
    h.store_page(1, middle)
    h.store_page(2, last)
    cfg = SMConfig.for_program(initial).set_wrap(0, 31).set_set_pins(27, 5)
    cfg.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    return cfg.set_in_pins(2).set_in_shift(True, False, 32).set_out_shift(True, False, 32)


def arm_usb(b, mode):
    h = b.host
    if mode == "driver":
        UsbDevice(h, USB_PROGRAMS, 2, HZ, addr=ADDR)
        return
    token, ack = token_word("SETUP", ADDR), 0xd280
    h.pin_match({2: 0, 3: 0})
    if mode != "no CRC":
        h.crc_config(0, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    if mode == "no coder":
        programs = [assemble_one(".program raw\n.side_set 1 opt\n" + src)
                    for src in (RAW_TOKEN, RAW_DATA, RAW_ACK)]
        c = paged(h, 0, programs)
        c.set_in_shift(True, True, 32).set_jmp_pin(2).set_out_pins(2, 2)
        c.set_sideset_pins(R.VPIN_CRC_EN).set_crc().set_clkdiv(4)
        h.sm_init(0, c)
        for word in (raw_levels(token, 32, 1) & ~1, 79, raw_levels(ack, 16, 2)):
            h.put(0, word)
    else:
        h.coder_config(nrzi=True, stuff=6, idle=0, pair=2)
        capture = CAPTURE.format(check=int(mode == "both"))
        verdict = "wait 1 gpio 24 [5]" if mode == "both" else "wait 1 irq 2"
        front = USB_FRONT.format(capture=capture, verdict=verdict)
        start(b, front, tx=(token, ack), in_pins=(2,), jmp_pin=(R.VPIN_LINE,),
              set_pins=(2, 2), out_pins=(2, 2), in_shift=(True, False, 32),
              out_shift=(True, False, 32), clkdiv=(4,), coder=(), enable=False,
              sideset_pins=(R.VPIN_CRC_EN,), crc=(mode == "both",))
        if mode == "no CRC":
            c = paged(h, 1, map(assemble_one, (USB_START, USB_CHECK, USB_COMPARE)))
            h.sm_init(1, c.set_jmp_pin(R.VPIN_LINE).set_coder())
            h.put(1, 0x800d)
    h.sm_set_pins(0, 2 << 2, 3 << 2)
    h.enable_in_sync(3 if mode == "no CRC" else 1)


def raw_levels(word, count, width):
    # The token for this address and the ACK do not need stuff bits.
    level = packed = 0
    for i in range(count):
        level ^= 1 ^ (word >> i & 1)
        packed |= (level if width == 1 else 2 - level) << (i * width)
    return packed


def run_usb(mode, phase, payload, bad=False, addr=ADDR):
    b = Sim()
    b.pads_in = 8
    arm_usb(b, mode)
    free = check_units(b, mode)
    b.run(10 * USB_BIT + phase)
    packet = usb.data("DATA0", payload)
    if bad:
        packet[-1] ^= 1
    line = usb.Line(USB_BIT).send(usb.token("SETUP", addr, 0)).idle(3).send(packet)
    t = len(b.out)
    for dp, dm in line.wave:
        b.pads_in = dp << 2 | dm << 3
        b.run(1)
    end = len(b.out) - USB_BIT
    b.run(30 * USB_BIT)
    driven = [i for i in range(t, len(b.oe)) if b.oe[i] & 12]
    if bad or addr != ADDR:
        assert not driven
        return
    assert driven and driven[0] >= end, (mode, phase, b.pc[-1], b.model.irq)
    assert driven == list(range(driven[0], driven[-1] + 1))
    assert all(b.oe[i] & 12 == 12 for i in driven)
    edge = next(i for i in driven if b.out[i] & 4)
    symbols = [(b.out[i] >> 2 & 1, b.out[i] >> 3 & 1)
               for i in range(edge + USB_BIT // 2, driven[-1] + 1, USB_BIT)]
    assert symbols == usb.symbols(usb.handshake("ACK"))
    sm = 1 if mode == "driver" else 0
    assert b.host.rx_level(sm) == (3 if mode == "driver" else 2)
    assert b"".join(b.host.get(sm).to_bytes(4, "little") for _ in range(2)) == payload
    if mode in ("no CRC", "no coder"):
        assert b.model.swaps == 2
    assert USB_MIN <= edge - end <= USB_MAX
    return edge - end, USB_MAX - (edge - end), free


PAGE = (EXAMPLES.parents[1] / "docs/what-each-addition-buys.md").read_text()
SECTION = PAGE.split("## Reply deadlines\n")[1].split("\n## ")[0]


def check_row(protocol, mode, results):
    first, spare, free = zip(*results)
    assert len(set(free)) == 1 and min(spare) >= 0
    label = {"both": "Both units", "no CRC": "CRC off", "no coder": "Line coder off",
             "driver": "Full device driver"}[mode]
    span = f"{min(first)}–{max(first)}"
    assert f"| {protocol} | {label} | {span} | {min(spare)} | {free[0]} |" in SECTION


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("case", ["normal", "stuffed", "bad"])
def test_can_ack(mode, case):
    ident, payload = (0, b"\xff\xff") if case == "stuffed" else (0x123, b"\x00\xff")
    assert len(payload) == 2
    results = [run_can(mode, phase, ident, payload, case == "bad") for phase in range(CAN_BIT)]
    if case != "bad":
        check_row("CAN", mode, results)


@pytest.mark.parametrize("mode", ("driver",) + MODES)
@pytest.mark.parametrize("case", ["normal", "stuffed", "bad"])
def test_usb_ack(mode, case):
    payload = b"\xff" * 8 if case == "stuffed" else bytes(REQUEST)
    assert len(payload) == 8
    results = [run_usb(mode, phase, payload, case == "bad") for phase in range(USB_BIT)]
    if case != "bad":
        check_row("Low-speed USB", mode, results)


@pytest.mark.parametrize("mode", ("driver",) + MODES)
def test_usb_other_address(mode):
    run_usb(mode, USB_BIT - 1, bytes(REQUEST), addr=ADDR ^ 1)


def test_deadline_numbers():
    prose = "\n".join(line for line in SECTION.splitlines() if not line.startswith("|"))
    numbers = [int(n.replace(",", "")) for n in re.findall(r"\b\d+(?:,\d{3})*\b", prose)]
    assert numbers == [HZ // 1_000_000, USB_BIT, CAN_BIT, len(REQUEST), USB_MIN, USB_MAX,
                       2, 2, int(can.Node(CAN_BIT).s * CAN_BIT), 35, len(list(crc_table()))]
