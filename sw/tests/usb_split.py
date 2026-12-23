"""One host script for the software model and the two compiled cores."""
from pathlib import Path

from mimic import peers_usb as usb, regs
from mimic.asm import assemble
from mimic.drivers.usb_device import UsbDevice, Control, token_word
from mimic.drivers.usb_keyboard import Keyboard, descriptors, report, REPORT

PROGRAMS = assemble((Path(__file__).parents[1]/"examples/usb_device.pio").read_text())
ADDR = 44
PAYLOAD = bytes.fromhex("ff 00 7e f8 f0 03 fc 51")
ACK, NAK = usb.handshake("ACK"), usb.handshake("NAK")
DESC = descriptors(0x1209, 1)
CASES = ("enumerate", "in", "out", "retry", "interrupt", "keyboard")


class Cable:
    """Bit 0..3 of delay add one clock to lower fall/rise, upper fall/rise."""
    peer = None
    last = 2
    count = 0

    def __init__(self, delay):
        self.delay = delay

    def sample(self, oe, out):
        self.count += 1
        assert self.count < 300000, "timeout"
        if self.peer is None:
            return 8
        assert oe in (0, 12), "drive"
        device = (out >> 2 & 1, out >> 3 & 1) if oe else None
        a, b = self.peer.clock(device)
        if oe:
            assert (a, b) == (0, 1), "collision"
        current = (out >> 2 & 3) if oe else a | (b << 1)
        captured = current
        for pin in (0, 1):
            edge = 2*pin + (current >> pin & 1)
            if self.delay >> edge & 1:
                captured ^= (self.last ^ current) & (1 << pin)
        self.last = current
        return captured << 2


def receive(h, endpoint, expected, label, confirm=True, addr=ADDR):
    yield from h.idle(100)
    yield from h.send(usb.token("IN", addr, endpoint))
    actual = yield from h.receive()
    assert actual == expected, label + ("-silent" if actual is None else "-wrong")
    if confirm and expected != NAK:
        yield from h.idle(3)
        yield from h.send(ACK)


def enumerate_all(h):
    log = []
    yield from usb.enumerate_device(log, ADDR)(h)
    device, cfg = DESC[1, 0], DESC[2, 0]
    expected = [device[:8], b"", device[:16], device, cfg[:9], cfg,
                DESC[3, 0], DESC[3, 1], "STALL", "STALL", b"", b"\x01"]
    assert len(log) == len(expected), "short-log"
    for (step, got), want in zip(log, expected):
        assert got == want, step + " " + str(got)[:45]


def exercise(connect, case, full, delay, ppm, registered, in_addr=ADDR):
    assert in_addr == ADDR or case in ("in", "interrupt")
    cable = Cable(delay)
    host = connect(cable)
    options = {"registered_input": True} if registered else {}
    keyboard = case == "keyboard"
    enum = case == "enumerate" or keyboard
    interrupt = keyboard or case == "interrupt"
    dev = UsbDevice(host, PROGRAMS, 3 if full else 2, 48000000 if full else 24000000,
                    full_speed=full, addr=0 if enum else in_addr, retry=case == "retry",
                    interrupt_in=1 if interrupt else None, **options)
    assert not host.bus.read(regs.INPUT_SYNC_BYPASS) & 12
    if registered:
        assert host.bus.read(regs.PIN_MATCH) == (4 << 16) | 4
    levels = 0
    if keyboard:
        keys = Keyboard(dev, 0x1209, 1)
        control = keys.control
    elif enum:
        control = Control(dev, DESC)
    elif case == "interrupt":
        dev.interrupt.queue(PAYLOAD)
    elif case in ("in", "retry"):
        dev.queue("DATA1", PAYLOAD)

    def script(h):
        nonlocal levels
        if enum:
            yield from enumerate_all(h)
            if keyboard:
                got = yield from usb.control(h, ADDR, [0x81, 6, 0, 34, 0, 0, 255, 0])
                assert got == REPORT, "report-descriptor"
                yield from receive(h, 1, usb.data("DATA0", report(0)), "initial")
                levels = 5
                yield from receive(h, 1, usb.data("DATA1", report(5)), "press", False)
                # Interrupt mode does not track ACKs. Characterize a lost one.
                yield from receive(h, 1, NAK, "press-lost-ack")
                levels = 0
                yield from receive(h, 1, usb.data("DATA0", report(0)), "release")
        elif case == "out":
            yield from h.idle(10)
            yield from h.send(usb.token("OUT", ADDR, 0))
            yield from h.idle(3)
            yield from h.send(usb.data("DATA1", PAYLOAD))
            assert (yield from h.receive()) == ACK, "out-ack"
        else:
            endpoint = int(interrupt)
            data = usb.data("DATA0" if interrupt else "DATA1", PAYLOAD)
            yield from receive(h, endpoint, data, "first-in", False, in_addr)
            if case == "retry":
                yield from receive(h, endpoint, data, "repeat-in")
            yield from receive(h, endpoint, NAK, "empty", addr=in_addr)
        yield from h.idle(64)

    bit = 4 if full else 16
    peer = cable.peer = usb.Host(script, bit * (1 + ppm/1e6), bit)
    while not peer.done:
        host.bus.idle(64)
        if keyboard:
            keys.poll(levels, cable.count // 48000)
        elif enum:
            control.poll()
        elif case == "retry":
            dev.sent()
    if enum:
        assert dev.addr == ADDR and control.configuration == 1, "configuration"
    elif case == "out":
        # request() exposes only empty status OUT. Inspect the CRC-checked FIFO.
        assert host.bus.read(regs.IRQ) & 8, "out-ready"
        words = [host.get(1) for _ in range(3)]
        assert words[2] == token_word("OUT", ADDR), "out-token"
        assert b"".join(w.to_bytes(4, "little") for w in words[:2]) == PAYLOAD, "out-data"
    elif interrupt:
        assert dev.interrupt.sent(), "pending"
    else:
        assert dev.sent(), "pending"
    assert not peer.babble and peer.turnaround, "no-reply"
    assert 2 <= min(peer.turnaround) <= max(peer.turnaround) <= (7.5 if full else 6.5), "turnaround"


def descriptor_probe(connect, full, mask, ppm, registered, addr=90):
    """Repeat the original address-90 request. Retry a missing handshake once."""
    request = bytes.fromhex("80 06 00 01 00 00 12 00")
    cable = Cable(mask)
    host = connect(cable)
    options = {"registered_input": True} if registered else {}
    dev = UsbDevice(host, PROGRAMS, 3 if full else 2, 48000000 if full else 24000000,
                    addr=addr, full_speed=full, **options)
    answers = []

    def script(h):
        yield from h.idle(10)
        for _ in range(2):
            start = h.t
            yield from h.send(usb.token("SETUP", addr, 0))
            yield from h.idle(3)
            yield from h.send(usb.data("DATA0", request))
            answers.append((yield from h.receive()))
            if answers[-1] == ACK:
                break
            yield from h.idle(round((start + 192*h.cpb - h.t)/h.cpb))
        yield from h.idle(40)

    bit = 4 if full else 16
    peer = cable.peer = usb.Host(script, bit * (1 + ppm/1e6), bit)
    while not peer.done:
        host.bus.idle(32)
    if ACK not in answers:
        return "missed-twice"
    if dev.request() != ("SETUP", request):
        return "bad-delivery"
    return "P" if len(answers) == 1 else "retry"
