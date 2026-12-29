"""DALI (building lighting): host drivers for sw/examples/dali.pio, which
sends a frame, and sw/examples/dali_rx.pio, which receives one. The two
programs are the same on both sides of the bus; what differs is the frames:
a controller sends commands of sixteen bits (DALI-2: also twenty-four) and
a lamp answers some of them with eight.

    lamp = DaliLamp(host, progs, rx_pin, tx_pin, div, address=5)
    while True:
        lamp.poll()                 # obeys, answers queries; lamp.level is the brightness

    bus = DaliController(host, progs, rx_pin, tx_pin, div)
    bus.command(5, 0x05, select=1)            # lamp 5: RECALL MAX LEVEL
    level = bus.query(5, QUERY_ACTUAL_LEVEL)  # None if nobody answered

`div` is clocks per tick; a bit is sixteen ticks, so for DALI's 1,200 bits a
second the tick is 52 microseconds. A DALI interface circuit has separate
pins for sending and receiving on the one pair of wires; so have these.
"""
from .. import regs as R
from ..host import SMConfig, _check

BROADCAST = 0x7F
OFF, RECALL_MAX_LEVEL, RECALL_MIN_LEVEL = 0x00, 0x05, 0x06
QUERY_STATUS, QUERY_GEAR_PRESENT, QUERY_ACTUAL_LEVEL = 0x90, 0x91, 0xA0
YES = 0xFF


def word(value, bits, rest=1):
    """The word dali_tx wants for a frame of `bits` bits: `rest` units of
    two bit times of quiet first (1 to 4), the length, the start bit and
    the bits."""
    if not isinstance(bits, int) or not 1 <= bits <= 24:
        raise ValueError("DALI bit count must be 1..24")
    if not isinstance(rest, int) or not 1 <= rest <= 4:
        raise ValueError("DALI rest must be 1..4")
    _check(value, (1 << bits) - 1, "DALI value")
    return (rest - 1) << 30 | bits << 25 | ((1 << bits) | value) << (24 - bits)


def frame(got):
    """A word from dali_rx as (value, bits). bits is 8, 16 or 24 for a
    frame; anything else was not one."""
    _check(got, 0xFFFFFFFF, "DALI receive word")
    bits = 0
    while got >> (bits + 1):                 # the place of the highest 1 (MicroPython has no bit_length)
        bits += 1
    return got & ((1 << bits) - 1), bits


def address_byte(address, select):
    """The first byte of a command: a short address (0 to 63) or BROADCAST,
    and the select bit: 0, the second byte is a brightness; 1, a command."""
    if not isinstance(address, int) or not (0 <= address <= 63 or address == BROADCAST):
        raise ValueError("DALI address must be 0..63 or 127 (broadcast)")
    _check(select, 1, "DALI select")
    return (address << 1) | select


class DaliTx:
    def __init__(self, host, sm, prog, pin, div):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_set_pins(pin, 1).set_out_shift(False, False, 32).set_clkdiv(div)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)          # the line rests high
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, address, data, rest=1):
        """A command of sixteen bits: the two bytes as they are."""
        _check(address, 255, "DALI address byte")
        _check(data, 255, "DALI data byte")
        self.host.put_blocking(self.sm, word(address << 8 | data, 16, rest))

    def send24(self, value, rest=1):
        """A DALI-2 command of twenty-four bits."""
        self.host.put_blocking(self.sm, word(value, 24, rest))

    def answer(self, data):
        """A lamp's answer: eight bits, six bit times of rest before it.
        With the bit time the receiver needs to see that the command is
        over, the answer begins 6.5 to 7 ms after the command's last rise
        if the host is instant, and the rule (5.5 to 10.5 ms) leaves the
        host 3.5 ms to read the command and call this."""
        self.host.put_blocking(self.sm, word(data, 8, rest=3))


class DaliRx:
    def __init__(self, host, sm, prog, pin, div):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, False, 32)
        c.set_watchdog(prog.public["end"], 4).set_clkdiv(div)        # one bit time without a change ends a frame
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        host.set_enabled(1 << sm)

    def frames(self):
        """Everything that has ended since the last call, as (value, bits)."""
        out = []
        while not self.host.rx_empty(self.sm):
            out.append(frame(self.host.get(self.sm)))
        return out

    def rounds(self):
        """1 if the stall watchdog has gone round since the last call, else
        0. While the line rests it goes round every 17 ticks, a little
        over a bit time. That is a clock for a host that has none: after n
        calls that returned 1 the line has been quiet for 17 (n - 2) ticks
        at least, however slowly the host looks."""
        bit = 1 << (R.FDEBUG_WDT_LSB + self.sm)
        if self.host.bus.read(R.FDEBUG) & bit:
            self.host.bus.write(R.FDEBUG, bit)
            return 1
        return 0

    def poll(self):
        """The same for a listener that only wants commands: (address byte,
        data byte) for a frame of sixteen bits, None for anything else."""
        return [((value >> 8) & 0xFF, value & 0xFF) if bits == 16 else None for value, bits in self.frames()]


class DaliLamp:
    """The lamp's side (control gear): obeys the commands sent to its short
    address or to everybody, and answers three queries. `level` is the
    brightness, 0 (off) to 254. Call poll() often: an answer must be on
    its way 3.5 ms after the command has ended."""

    def __init__(self, host, progs, rx_pin, tx_pin, div, address=0, rx_sm=0, tx_sm=1):
        self.address, self.level, self.min_level = address, 254, 1
        self.commissioning = None
        self.tx = DaliTx(host, tx_sm, progs["dali_tx"], tx_pin, div)
        # the receiver only now: until the line above, our own pin held the bus low
        self.rx = DaliRx(host, rx_sm, progs["dali_rx"], rx_pin, div)

    def enable_search(self, clock_ms, random24):
        """Enable short-address commissioning. Call before INITIALISE."""
        self.commissioning = Commissioning(self, clock_ms, random24)

    def poll(self):
        """Commands meant for this lamp since the last call, as (select,
        data), after obeying and answering them."""
        mine = []
        for value, bits in self.rx.frames():
            if bits != 16:
                continue                                   # an answer of another lamp, or noise
            first, data = value >> 8, value & 0xFF
            if self.commissioning is not None:
                self.commissioning.accept(first, data)
            if first >> 1 not in (self.address, BROADCAST):
                continue
            select = first & 1
            mine.append((select, data))
            if not select:
                if data != 0xFF:                           # 255 is "stay as you are"
                    self.level = data
            elif data == OFF:
                self.level = 0
            elif data == RECALL_MAX_LEVEL:
                self.level = 254
            elif data == RECALL_MIN_LEVEL:
                self.level = self.min_level
            elif data == QUERY_GEAR_PRESENT:
                self.tx.answer(YES)
            elif data == QUERY_ACTUAL_LEVEL:
                self.tx.answer(self.level)
            elif data == QUERY_STATUS:
                self.tx.answer(0x04 if self.level else 0x00)       # bit 2: the lamp is on
        return mine


class DaliController:
    """The controller's side (control device): sends commands and reads
    the answers. Its receiver hears its own commands too, as on the real
    bus; `garbled` counts those that came back different from what was
    sent (somebody else was talking)."""

    def __init__(self, host, progs, rx_pin, tx_pin, div, rx_sm=0, tx_sm=1):
        self.host, self.sent, self.garbled = host, [], 0
        self.tx = DaliTx(host, tx_sm, progs["dali_tx"], tx_pin, div)
        self.rx = DaliRx(host, rx_sm, progs["dali_rx"], rx_pin, div)

    def command(self, address, data, select=1):
        first = address_byte(address, select)
        _check(data, 255, "DALI data byte")
        self.sent.append((first << 8 | data, 16))
        self.tx.send(first, data, rest=2)

    def level(self, address, brightness):
        self.command(address, brightness, select=0)

    def heard(self):
        """Frames on the bus that were not our own commands coming back."""
        others = []
        for got in self.rx.frames():
            if self.sent and got[1] != 8:
                self.garbled += got != self.sent.pop(0)
            else:
                others.append(got)
        return others

    def query(self, address, data, wait=None, tries=100000):
        """Send a query and return the answer's byte, or None if no lamp
        answered. The time is taken from the bus, not from the host: once
        our own question has come back, the receiver's watchdog goes round
        every 17 ticks while the line rests, and after 16 rounds (12 ms
        at least; an answer must begin within 10.5) nobody is going to
        answer. `wait`: called between looks at the receiver (a simulation
        lets time pass there). TimeoutError if our question has not come
        back after `tries` looks: the bus is not working."""
        self.command(address, data)
        return self._answer(wait, tries)

    def special(self, first, data=0, wait=None, tries=100000):
        """A commissioning command with its raw first byte. Wait for a
        backward frame or a quiet bus, including after a write."""
        if not 0 <= data <= 255 or first not in (0xa1, 0xa5, 0xa7, 0xa9, 0xab, 0xb1,
                                                 0xb3, 0xb5, 0xb7, 0xb9, 0xbb):
            raise ValueError("invalid search command")
        self.sent.append((first << 8 | data, 16))
        self.tx.send(first, data, rest=4)
        return self._answer(wait, tries)

    def commission_one(self, address, delay_ms, wait=None):
        """Find an unaddressed lamp by its 24-bit random address. Return
        that value after assigning and verifying the requested free short
        address, or None on no response. Use on an otherwise quiet bus.
        delay_ms must allow the lamp to keep running.
        """
        if not 0 <= address < 64:
            raise ValueError("short address must be in 0..63")

        def send(cmd, data=0):
            answer = self.special(cmd, data, wait)
            if answer is not None:
                delay_ms(10)
            return answer

        def compare(value):
            send(0xb1, value >> 16)
            send(0xb3, value >> 8 & 255)
            send(0xb5, value & 255)
            return send(0xa9) == YES

        try:
            for cmd, data in ((0xa5, 255), (0xa7, 0)):
                send(cmd, data)
                send(cmd, data)
            delay_ms(100)
            low, high = 0, 0xffffff
            if not compare(high):
                return None
            while low < high:
                mid = (low + high) // 2
                if compare(mid):
                    high = mid
                else:
                    low = mid + 1
            if not compare(low):
                raise RuntimeError("lamp no longer responds")
            encoded = address * 2 + 1
            send(0xb7, encoded)
            if send(0xb9, encoded) != YES:
                raise RuntimeError("short address not verified")
            send(0xab)
            return low
        finally:
            send(0xa1)

    def _answer(self, wait, tries):
        quiet = 0
        for _ in range(tries):
            for value, bits in self.heard():
                if bits == 8 and not self.sent:
                    return value
            if self.sent:
                self.rx.rounds()                           # rounds from before our question do not count
            else:
                quiet += self.rx.rounds()
                if quiet >= 16:
                    return None
            if wait is not None:
                wait()
        raise TimeoutError("our own question did not come back from the bus")


class Commissioning:
    """DALI short-address search for one lamp. The host supplies monotonic
    milliseconds (without wrap during the session) and fresh 24-bit draws.
    The short address lives in RAM. Write it to persistent storage on the
    host if it must survive power loss.
    """

    def __init__(self, lamp, clock_ms, random24):
        self.lamp = lamp
        self.clock_ms, self.random24 = clock_ms, random24
        self.until = 0
        self.random = None
        self.search = 0xffffff
        self.withdrawn = False
        self.previous = None

    def accept(self, cmd, data):
        now = self.clock_ms()
        previous, self.previous = self.previous, None
        if cmd == 0xa1:                        # TERMINATE
            self.until = 0
            return
        if cmd in (0xa5, 0xa7):                # INITIALISE, RANDOMISE
            if not previous or previous[:2] != (cmd, data) or now - previous[2] > 100:
                self.previous = (cmd, data, now)
                return
            if cmd == 0xa5:
                address = self.lamp.address
                selected = 255 if address is None else 2 * address + 1
                if data in (0, selected):
                    self.until = now + 15 * 60 * 1000
                    self.withdrawn = False
            elif now < self.until:
                value = self.random24()
                if not 0 <= value <= 0xffffff:
                    raise ValueError("need a 24-bit random address")
                self.random = value
            return
        if now >= self.until or self.withdrawn or self.random is None:
            return
        if cmd in (0xb1, 0xb3, 0xb5):            # SEARCHADDR H, M, L
            shift = (0xb5 - cmd) * 4
            self.search = (self.search & ~(255 << shift)) | (data << shift)
        elif cmd == 0xa9:                        # COMPARE
            if self.random <= self.search:
                self.lamp.tx.answer(YES)
        elif self.random == self.search:
            if cmd == 0xab:                      # WITHDRAW
                self.withdrawn = True
            elif cmd == 0xb7:                    # PROGRAM SHORT ADDRESS
                if data == 255:
                    self.lamp.address = None
                elif data & 1 and data < 128:
                    self.lamp.address = data >> 1
            elif cmd == 0xbb:                    # QUERY SHORT ADDRESS
                addr = self.lamp.address
                self.lamp.tx.answer(255 if addr is None else 2 * addr + 1)
        if cmd == 0xb9 and self.lamp.address is not None and data == 2 * self.lamp.address + 1:
            self.lamp.tx.answer(YES)             # VERIFY SHORT ADDRESS
