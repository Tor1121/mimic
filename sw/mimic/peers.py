"""The other end of the wire: behavioural models of devices, for tests.

Each model works on sampled pin levels and knows its protocol, not PIO. They
are used by the model tests (sw/tests) and by the whole-chip tests (test/),
so a protocol program is always checked against something that was not
written to match it.
"""


class I2CSlave:
    def __init__(self, addr, size=256):
        self.addr = addr
        self.mem = [0] * size
        self.ptr = 0
        self.sda_out = 1          # 0 = pulling the line low
        self.scl_out = 1
        self.hold_scl = False     # test hook: stretch the clock for as long as this is set
        self.scl = self.sda = 1
        self.phase = "idle"
        self.bits = 0
        self.shift = 0
        self.first_write = True

    def step(self, scl, sda):
        """Advance by one sample of the bus levels."""
        was_scl, was_sda = self.scl, self.sda
        self.scl, self.sda = scl, sda
        if scl and was_scl and was_sda and not sda:                 # START
            self.phase, self.bits, self.shift = "addr", 0, 0
            self.sda_out = 1
        elif scl and was_scl and not was_sda and sda:               # STOP
            self.phase = "idle"
            self.sda_out = 1
        elif scl and not was_scl:
            self._rising(sda)
        elif was_scl and not scl:
            self._falling()
        self.scl_out = 0 if (self.hold_scl and not scl) else 1

    def _rising(self, sda):
        if self.phase == "idle":
            return
        self.bits += 1
        if self.bits <= 8:
            self.shift = ((self.shift << 1) | sda) & 0xFF
        elif self.phase == "read":
            self.master_ack = not sda

    def _falling(self):
        if self.phase == "idle":
            return
        if self.bits == 8:                                          # byte done: ACK slot next
            if self.phase == "addr":
                if self.shift >> 1 == self.addr:
                    self.sda_out = 0
                    self.next = "read" if self.shift & 1 else "write"
                    self.first_write = True
                else:
                    self.phase = "idle"
            elif self.phase == "write":
                if self.first_write:
                    self.ptr, self.first_write = self.shift, False
                else:
                    self.mem[self.ptr % len(self.mem)] = self.shift
                    self.ptr += 1
                self.sda_out = 0
            else:
                self.sda_out = 1                                    # let the master ACK
        elif self.bits == 9:                                        # ACK slot over
            self.bits, self.shift = 0, 0
            if self.phase == "addr":
                self.phase = self.next
            elif self.phase == "read" and not self.master_ack:
                self.phase = "idle"
            self.sda_out = 1
            if self.phase == "read":
                self.out = self.mem[self.ptr % len(self.mem)]
                self.ptr += 1
                self.sda_out = self.out >> 7 & 1
        elif self.phase == "read":
            self.sda_out = self.out >> (7 - self.bits) & 1


def decode_i2c(scl, sda):
    """Decode sampled bus levels into ["S", (byte, acked), ..., "P", ...]."""
    out, bits = [], None
    for i in range(1, len(scl)):
        if scl[i] and scl[i - 1]:
            if sda[i - 1] and not sda[i]:
                out.append("S")
                bits = []
            elif not sda[i - 1] and sda[i]:
                out.append("P")
                bits = None
        elif scl[i] and not scl[i - 1] and bits is not None:
            bits.append(sda[i])
            if len(bits) == 9:
                out.append((int("".join(map(str, bits[:8])), 2), bits[8] == 0))
                bits = []
    return out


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


def decode_dmx(wave, cycles_per_bit=4):
    """Decode a sampled DMX512 line into frames, each a list of slot bytes
    starting with the start code, and check the timing a receiver relies on:
    a break of at least 22 bit times, a mark of at least 2, two stop bits."""
    n = cycles_per_bit
    frames = []
    i = 0
    while i < len(wave):
        # a break: low for much longer than a slot can keep the line low (9 bits)
        j = i
        while j < len(wave) and wave[j] == 0:
            j += 1
        if j - i < 10 * n:
            i = j + 1
            continue
        if j == len(wave):
            break
        assert j - i >= 22 * n, f"break of {j - i} samples is too short"
        k = j
        while k < len(wave) and wave[k] == 1:
            k += 1
        assert k - j >= 2 * n, f"mark after break of {k - j} samples is too short"
        slots = []
        while k + 11 * n <= len(wave):               # k is at a falling edge: a start bit
            low = k
            while low < len(wave) and wave[low] == 0:
                low += 1
            if low - k >= 10 * n:                    # the next break
                break
            mid = k + n // 2
            assert wave[mid] == 0, "start bit glitch"
            slots.append(sum(wave[mid + (b + 1) * n] << b for b in range(8)))
            assert wave[mid + 9 * n] == 1 and wave[mid + 10 * n] == 1, "stop bits missing"
            k = mid + 10 * n
            while k < len(wave) and wave[k] == 1:    # idle until the next start bit
                k += 1
        frames.append(slots)
        i = k
    return frames
