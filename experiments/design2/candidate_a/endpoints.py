"""Two live two-bit measurements, with one parallel address port and no polling by a host."""
from collections import namedtuple

Request = namedtuple("Request", "address width a b")
SLOT = 24
WIDTHS = (1, 2, 3, 4, 5, 8)


def request(address, width, a, b):
    if not (0 <= address < 128 and width in WIDTHS and 0 <= a < 4 and 0 <= b < 4):
        raise ValueError("invalid request")
    return Request(address, width, a, b)


def reply(address):
    if address & 0x7a == 0x2a:
        return 1
    if address & 0x7c == 0x54:
        return 2
    return 0


def stimuli():
    # One extra idle sample per sweep advances the launch by one phase.
    for phase in range(24):
        if phase:
            yield None
        for w in WIDTHS:
            for addr in range(128):
                a = (addr + phase + w) % 4
                b = (a + 1 + phase // 8) % 4
                yield request(addr, w, a, b)


def inputs(r):
    # The master's chip select stays high on pad 8. A sampled address
    # outside the request is deliberately different and can be a hit.
    sensor = r.a << 13 | r.b << 11
    active = sensor | 0x100 | r.address
    idle = sensor | 0x180 | (84 if r.address < 64 else 42)
    return active, idle


def direct(pin):
    return f"""
.program selected
.side_set 1 opt
.wrap_target
    wait 1 gpio {pin}
    mov pins, pins side 1
    wait 0 gpio {pin}
    nop side 0
.wrap
"""


def poll(offset):
    # One instruction takes a snapshot of address, strobe and data.
    # A miss costs 3 clocks, a hit 12. Both preserve the sample phase.
    return f"""
.program sample_address
.side_set 1 opt
    set y, 21 [{offset}]
.wrap_target
sample:
    mov osr, pins
    out x, 6
    jmp x!=y sample
    out null, 3
    out pins, 2 side 1 [6]
    nop side 0
.wrap
"""


def arm(host, program):
    """Use the two comparators, or one comparator plus one or three samplers."""
    from mimic.asm import assemble_one
    from mimic.host import SMConfig
    from mimic import regs as R

    if program not in ("two", "poll", "three"):
        raise ValueError("unknown decoder")
    if program == "two" and not hasattr(R, "PIN_MATCH_B"):
        raise ValueError("the second comparison needs the candidate")
    words = []

    def load(i, source, base, select):
        image = assemble_one(source)
        host.load_program(image, i)
        cfg = SMConfig.for_program(image)
        cfg.set_in_pins(base).set_out_pins(8, 2).set_sideset_pins(select)
        cfg.set_out_shift(True, False, 32)
        host.sm_init(i, cfg)
        words.append(len(image.instructions))

    # Address A ignores bits 0 and 2. Address B ignores bits 0 and 1.
    host.pin_match({7: 0, 6: 0, 5: 1, 4: 0, 3: 1, 1: 1})
    load(0, direct(R.VPIN_MATCH), 13, 12)
    if program == "two":
        host.pin_match({7: 0, 6: 1, 5: 0, 4: 1, 3: 0, 2: 1}, second=True)
        load(1, direct(R.VPIN_MATCH_B), 11, 13)
    else:
        for offset in range(3 if program == "three" else 1):
            load(1 + offset, poll(offset), 2, 13)
    host.enable_in_sync((1 << len(words)) - 1)
    return words


def scan(sim, item):
    active, idle = inputs(item)
    start = len(sim.out)
    sim.pads_in = active
    sim.run(item.width)
    sim.pads_in = idle
    sim.run(SLOT - item.width)
    assert sim.oe[start:] == [0] * SLOT
    wave = []
    for k, val in enumerate(sim.out[start:], 1):  # First sampling edge is 1.
        if val >> 12 & 3:
            wave.append((val >> 12 & 3, val >> 8 & 3, k))
    return wave
