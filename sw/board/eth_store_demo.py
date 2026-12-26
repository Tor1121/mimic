"""Answer ARP and ping through the store, on the 40 MHz Ethernet build.

    >>> import pico_fpga, eth_store_demo
    >>> host = pico_fpga.connect(clk_hz=40000000)
    >>> eth_store_demo.run(host)

Use the wiring of step 5 in flow/fpga/de10_standard/README.md. With
169.254.77.1/16 on the computer's port, try ping -s 1472 169.254.77.77
on Linux. That makes 1,518 bytes on the wire, counting the four CRC bytes.

One frame at a time. While the Pico reads it and writes any answer, the
chip keeps sending link pulses but misses other frames. The store is
reused for the answer. Ctrl-C stops the script.
"""
import eth_ping
from mimic import regs as R
from mimic.drivers.ethernet import Ethernet, StoreEthernet
from mimic.program import Program

# Assembled from examples/ethernet_store_rx.pio. The Pico has no assembler.
RX = Program("ethernet_store_rx", [
    0xA045, 0x0060, 0xE037, 0x4064, 0x4025, 0x4025, 0xA0E6,
    0x602E, 0xA0C3, 0xC045, 0x00CA, 0x00CD, 0x000B, 0xE001,
    0x4001, 0x004E, 0x00D0, 0x8020, 0x4002, 0x8020, 0xE000,
], wrap=20, public={"idle": 10, "end": 17})


class _Port(StoreEthernet):
    """Use the plain Host from pico_fpga. Read straight into a bytearray
    to avoid allocating hundreds of small byte strings on the Pico."""

    def __init__(self, host, td, rd, pulse_log2):
        super().__init__(host, eth_ping.TX, {RX.name: RX}, td, rd, pulse_log2)
        self._tx_cfg.set_out_shift(True, True, 16)
        host.bus.write(R.sm_reg(3, R.SM_SHIFTCTRL), self._tx_cfg.shiftctrl)

    def listen(self):
        # Machine 0 into words 0..760, including the tail and CRC verdict.
        self.host.bus.write(R.STREAM_RX, (1 << 31) | (self.WORDS << 16))
        Ethernet.listen(self)

    def receive(self):
        bus = self.host.bus
        bus.idle(1)              # give the stream a turn even in a tight poll
        bits = self._received_bits()
        if bits is None:
            return None
        # X wraps on the first excess bit. _received_bits caps the count
        # at ROOM + 1, so the last complete word is still in the store.
        if (bus.read(R.STREAM_RX) & 1023) < bits // 16 + 2:
            return None          # the last push has not reached the store
        bus.write(R.STREAM_RX, 0)
        self.listening = False
        bus.write(R.STORE_PTR, 0)
        raw = bytearray(bits // 8)
        for i in range(0, len(raw) - 1, 2):
            word = bus.read(R.STORE_DATA)
            raw[i] = word & 255
            raw[i + 1] = word >> 8
        tail = bus.read(R.STORE_DATA)       # always pushed, even when empty
        if bits % 16 >= 8:
            raw[-1] = (tail >> (16 - bits % 16)) & 255  # discard any stray bits
        crc_ok = bus.read(R.STORE_DATA) & (1 << 14)
        if bits > self.ROOM:
            state = "too long for this script"
        elif bits < 64 * 8:
            state = "cut short"
        elif bits % 8 or not crc_ok:
            state = "bad CRC"
        else:
            state = "good"
        return bytes(raw), state

    def send_reply(self, reply):
        # Machine 0 has parked and released the CRC unit. Feed machine 3
        # directly from the store, one half-word per pull (up to 763 words).
        bus = self.host.bus
        data = reply + bytes(max(0, self.TX_MIN - len(reply)))
        bus.write(R.STORE_PTR, 0)
        for word in (62, len(data) * 8 - 2, 0x5555, 0x5555, 0x5555, 0xD555):
            bus.write(R.STORE_DATA, word)
        for i in range(0, len(data), 2):
            bus.write(R.STORE_DATA, int.from_bytes(data[i:i + 2], "little"))
        end = 6 + (len(data) + 1) // 2
        bus.write(R.STREAM_TX, (1 << 31) | (3 << 28) | (end << 16))
        bus.idle(16)                 # let the stream prime the FIFO
        bus.write(R.IRQ_FORCE, 1 << self.GO)
        while not self.sent():        # finish using the store and CRC before rearming
            bus.idle(64)


def _answer(eth, raw, state):
    if state == "good":
        reply = eth_ping.answer(raw[:-4])
        if reply is not None:
            eth.send_reply(reply)
            return state + " answered " + ("ARP" if reply[12:14] == b"\x08\x06" else "ping")
    return state


def _clear(host):
    host.bus.write(R.STREAM_TX, 0)
    host.bus.write(R.STREAM_RX, 0)
    host.clear()


def capture(host, handle, log, td, rd, count, wait, pulse_log2):
    """Shared with eth_dump. Call handle once before reusing the store."""
    _clear(host)
    try:
        eth = _Port(host, td, rd, pulse_log2)
        eth.listen()
        done = 0
        while count is None or done < count:
            got = eth.receive()
            if got is None:
                if wait is not None:
                    wait()
                continue
            raw, state = got
            prefix = ">" if state == "too long for this script" else ""
            line = "%s%d %s" % (prefix, len(raw), handle(eth, raw, state))
            done += 1
            if count is None or done < count:
                eth.listen()             # before printing, in case another frame follows
            log(line)
        return True
    finally:
        _clear(host)


def run(host, log=print, td=4, rd=6, count=None, wait=None, pulse_log2=18):
    """Print one line per received frame. count includes frames left unanswered."""
    return capture(host, _answer, log, td, rd, count, wait, pulse_log2)
