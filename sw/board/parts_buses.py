"""CAN, Modbus RTU and DMX512 on real pairs of wires, with a laptop's USB
adapter at the other end (docs/parts-tests.md). The laptop runs a program
of sw/pc/ and checks what it hears; its verdict comes back over the bus, so
the Pico prints PASS or FAIL for both directions."""
from mimic import regs as R
from mimic.drivers.modbus import ModbusDevice, ModbusTx

import parts_lib as lib

CAN_TXD, CAN_RXD = 4, 5
DI, RO, DE = 2, 3, 10                               # first MAX3485, DE and /RE joined
RO2 = 1                                             # the second one's receiver


# ---- CAN ----------------------------------------------------------------------

def can(host, log, clk_hz, bitrate=125000, frames=20, wait_ms=500):
    """Each frame has to be acknowledged by the adapter's own CAN controller
    and answered by the laptop with every data bit the other way round."""
    import parts_programs
    from mimic.drivers.can import CanNode
    progs = {"can_tx": parts_programs.can_tx, "can_arb": parts_programs.can_arb, "can_rx": parts_programs.can_rx}
    node = CanNode(host, progs, CAN_TXD, CAN_RXD, clk_hz=clk_hz, bitrate=bitrate)
    lib.sleep_ms(5)
    acknowledged = answered = 0
    for k in range(frames):
        data = bytes([k, 0x00, 0xFF, 0x55, 0xAA, 0x0F, k ^ 255, 0x80])
        want = (0x200 + k, bytes(b ^ 255 for b in data), False)
        before = len(node.tx.acked)
        node.send(0x100 + k, data)
        late, heard = lib.Until(wait_ms), []
        while want not in heard and not late.over():
            heard += node.poll()
        acked = len(node.tx.acked) > before and node.tx.acked[-1]
        acknowledged += bool(acked)
        answered += want in heard
        if not acked:
            log("CAN frame %d: nobody acknowledged it" % k)
            break                                   # (the chip would go on; a lone node has nobody to ask)
        if want not in heard:
            log("CAN frame %d: acknowledged, but the answer was %s" % (
                k, ", ".join("%03x %s" % (i, lib.hexs(d)) for i, d, _ in heard) or "missing"))
    ok = acknowledged == answered == frames and not node.rx.bad
    log("CAN at %d bit/s: %d of %d frames acknowledged, %d answered, %d damaged ones heard: %s"
        % (bitrate, acknowledged, frames, answered, node.rx.bad, lib.verdict(ok)))
    return ok


# ---- Modbus RTU -----------------------------------------------------------------

class DrivenTx(ModbusTx):
    """The transmitter with the RS-485 driver switched on around each frame."""

    def __init__(self, host, sm, prog, pin, div, enable_pad, helper):
        ModbusTx.__init__(self, host, sm, prog, pin, div)
        self.pad, self.helper = enable_pad, helper
        self.driver(0)

    def driver(self, on):
        self.host.sm_set_pins(self.helper, on << self.pad, 1 << self.pad)

    def send(self, frame):
        self.driver(1)
        ModbusTx.send(self, frame)

    def idle(self):
        done = ModbusTx.idle(self)
        if done:
            self.driver(0)
        return done


GOOD, BAD = 0x600D, 0x0BAD                          # what the laptop writes into register 15 at the end


def modbus(host, log, clk_hz, baud=9600, address=0x11, seconds=60, least=50):
    """Mimic is the device, the laptop the master with other people's Modbus
    library (sw/pc/parts_modbus.py)."""
    import programs
    progs = {"modbus_tx": programs.modbus_tx, "modbus_rx": programs.modbus_rx}
    div = clk_hz / (8 * baud)
    device = ModbusDevice(host, progs, RO, DI, div, address=address)
    device.tx = DrivenTx(host, 1, programs.modbus_tx, DI, div, DE, 3)
    device.registers[:4] = [0x1234, 0xABCD, 0x0000, 0xFFFF]
    log("Modbus: device %d at %d baud. Start sw/pc/parts_modbus.py on the laptop now. %d s."
        % (address, baud, seconds))
    count, late = 0, lib.Until(seconds * 1000)
    while not late.over() and device.registers[15] not in (GOOD, BAD):
        count += len(device.poll())
    said = device.registers[15]
    ok = said == GOOD and count >= least
    log("Modbus: %d requests answered (at least %d), the laptop says %s: %s"
        % (count, least, {GOOD: "all right", BAD: "something was wrong"}.get(said, "nothing"), lib.verdict(ok)))
    return ok


# ---- DMX512 -----------------------------------------------------------------------

SLOTS = 24


def levels(seq):
    """24 lighting levels: two marks, a number, a pattern and a sum."""
    out = [0xA5, 0x5A, seq] + [(37 * k + 11 * seq) & 255 for k in range(SLOTS - 4)]
    return out + [sum(out) & 255]


class DmxLine:
    """dmx_tx on machine 0 and dmx_rx on machine 1. The store collects the
    received slots: they come every 44 us, faster than a Pico asks."""

    def __init__(self, host, clk_hz, listen_on):
        import programs
        from mimic.drivers.dmx import DmxRx, DmxTx
        self.host = host
        self.tx = DmxTx(host, 0, programs.dmx_tx, DI, clk_hz)
        self.rx = DmxRx(host, 1, programs.dmx_rx, listen_on, clk_hz)
        host.bus.write(R.sm_reg(1, R.SM_EXTCTRL), 1 << R.EXTCTRL_HOSTRX_TOP_LSB)     # the store takes the byte's half

    def driver(self, on):
        self.host.sm_set_pins(3, on << DE, 1 << DE)

    def listen(self):
        self.host.bus.write(R.STREAM_RX, 0)
        while not self.host.rx_empty(1):
            self.host.get(1)
        self.host.bus.write(R.STREAM_RX, (SLOTS << 16) | 1 << 28 | 1 << 31)

    def heard(self):
        """The slots of a complete frame, or None while some are missing."""
        if self.host.bus.read(R.STREAM_RX) >> 31:
            return None
        self.host.bus.write(R.STORE_PTR, 0)
        return [(self.host.bus.read(R.STORE_DATA) >> 8) & 255 for _ in range(SLOTS)]

    def send(self, slots):
        self.tx.send(slots)
        while not self.tx.idle():
            pass


def _wait(line, ms):
    late = lib.Until(ms)
    got = line.heard()
    while got is None and not late.over():
        got = line.heard()
    return got


def rs485(host, log, clk_hz, frames=20):
    """Both modules on one pair, no laptop: the first drives it, the second
    listens. It checks the wiring before the adapter joins."""
    line = DmxLine(host, clk_hz, RO2)
    line.driver(1)
    good = 0
    for seq in range(frames):
        line.listen()
        line.send(levels(seq))
        got = _wait(line, 50)
        good += got == levels(seq)
        if got != levels(seq):
            log("RS-485 frame %d: the second module gave %s" % (seq, lib.hexs(got)))
    line.driver(0)
    log("RS-485: %d of %d frames went over the pair: %s" % (good, frames, lib.verdict(good == frames)))
    return good == frames


def dmx(host, log, clk_hz, frames=20, seconds=40, wait_ms=300):
    """Mimic sends a frame of lighting levels and lets go of the pair. The
    laptop (sw/pc/parts_dmx.py) answers only a frame it has read without a
    fault, with every level the other way round."""
    line = DmxLine(host, clk_hz, RO)
    log("DMX512: keep sw/pc/parts_dmx.py running on the laptop. %d s." % seconds)
    good = asked = 0
    late = lib.Until(seconds * 1000)
    while good < frames and not late.over():
        want = [v ^ 255 for v in levels(asked & 255)]
        line.driver(1)
        line.send(levels(asked & 255))
        line.driver(0)
        line.listen()
        got = _wait(line, wait_ms)
        if got == want:
            good += 1
        elif got is not None or good:
            log("DMX512 frame %d: the laptop's answer was %s" % (asked, lib.hexs(got)))
            if good:
                break                               # it had begun to answer: a gap is a fault
        asked += 1
    log("DMX512: %d of %d frames answered in a row: %s" % (good, frames, lib.verdict(good == frames)))
    return good == frames
