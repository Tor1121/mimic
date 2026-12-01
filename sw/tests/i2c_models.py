"""An I2C slave and an I2C bus decoder, for testing the master.

Both work on sampled SCL/SDA levels and know nothing about PIO. The slave is a
small register file (like a serial EEPROM): the first byte written sets a
pointer, further bytes are stored, reads return bytes from the pointer on.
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
