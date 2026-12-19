"""Small serial device profiles. Host polls the register bus between bytes.
UART uses 32 clocks per bit. For the shared wire, RX also sees the echo.
"""
from ..asm import assemble_one
from ..host import SMConfig


def machine(host, sm, source, out=0, right=False):
    p = assemble_one(source)
    host.load_program(p, sm)
    c = SMConfig.for_program(p)
    c.set_in_pins(0).set_out_pins(out, 1).set_set_pins(out, 1).set_jmp_pin(0)
    c.set_in_shift(right, False, 32).set_out_shift(right, False, 32)
    host.sm_init(sm, c)


RX = """
.program receiver
    wait 0 pin 0 [30]
    set x, 7 [15]
bit:
    in pins, 1 [30]
    jmp x-- bit
    wait 1 pin 0 [15]
    push
"""
TX = """
.program sender
    pull
    set x, 7
    set pindirs, 1
    set pins, 0 [31]
bit:
    out pins, 1 [30]
    jmp x-- bit
    set pins, 1 [31]
    set pindirs, 0
"""


class SerialDevice:
    """Host TX on pad 0, device TX on pad 1 (TMP107 shares pad 0).
    PAN1321 in command mode with flow control ready. Amulet string slots
    hold up to three characters plus NUL. TMP107 pre-addressed as 1.
    """
    def __init__(self, host, name):
        self.host, self.name = host, name
        self.request = bytearray()
        self.pending = bytearray()
        self.echo = 0
        pin = int(name != "TMP107")
        machine(host, 0, RX, right=True)
        machine(host, 1, TX, out=pin, right=True)
        host.sm_set_pins(1, 1 << pin, 1 << pin)
        host.set_enabled(3)

    def poll(self):
        if not self.host.rx_empty(0):
            byte = self.host.get(0) >> 24
            if self.echo:
                self.echo -= 1
            else:
                self.request.append(byte)
                if self._complete(self.request):
                    self.request.clear()
        if self.pending and not self.host.tx_full(1):
            self.host.put(1, self.pending.pop(0))

    def _complete(self, p):
        if self.name == "PAN1321":
            if not p.endswith(b"\r\n"):
                return False
            if p in (b"AT+JAAC=0\r\n", b"AT+JAAC=1\r\n"):
                self.host.store_write(0, [p[8]-48])
                self.pending.extend(b"OK\r\n")
            return True
        if self.name == "Amulet ASCII":
            if p == b"\xf0":
                return True
            if len(p) < 3:
                return False
            slot = int(p[1:3], 16) * 4
            if p[0] == 0xd7:
                if p[-1] != 0:
                    return False
                if len(p) <= 7:
                    self.host.store_write(slot, p[3:])
                    self.pending.append(0xf0)
            elif p[0] == 0xd2:
                text = bytes(self.host.store_read(slot, 4)).split(b"\0")[0]
                self.pending.extend(b"\xe2" + p[1:3] + text + b"\0")
            return True
        if self.name == "TMP107":
            if len(p) < 3:
                return False
            if p[:3] == b"\x55\x08\xa2":
                if len(p) < 5:
                    return False
                self.host.store_write(2, [int.from_bytes(p[3:], "little") & 0xfffc])
            elif p == b"\x55\x0a\xa2":
                value, = self.host.store_read(2, 1)
                self.pending.extend(value.to_bytes(2, "little"))
                self.echo = 2
            return True
        raise ValueError(self.name)


# MDC on pad 1, MDIO on pad 0. Skip preamble ones. The host sees
# ST/OP/PRTAD/DEVAD during turnaround and returns an OE bit followed
# by the 16 data bits for a read. TA[0] is driven low only on a read.
MDIO = """
.program module
pre:
    wait 1 pin 1
    jmp pin skip
    set x, 12
header:
    wait 0 pin 1
    wait 1 pin 1
    in pins, 1
    jmp x-- header
    push
    pull
    wait 0 pin 1
    wait 1 pin 1
    wait 0 pin 1
    set pins, 0
    out pindirs, 1
    wait 1 pin 1
    set x, 15
data:
    wait 0 pin 1
    out pins, 1
    wait 1 pin 1
    in pins, 1
    jmp x-- data
    wait 0 pin 1
    set pindirs, 0
    push
    jmp pre
skip:
    wait 0 pin 1
"""


class Cfp:
    """Clause 45 management port 0, device 1, two selected registers."""
    def __init__(self, host):
        self.host = host
        self.reg, self.op = None, None
        host.store_write(0, [0x0e, 0x32])
        machine(host, 0, MDIO)
        host.set_enabled(1)

    def poll(self):
        if self.host.rx_empty(0):
            return
        word = self.host.get(0)
        if self.op is None:
            self.op = (word >> 10) if word & 1023 == 1 else -1
            slot = {0x8000: 0, 0xa010: 1}.get(self.reg)
            answer = 0
            if self.op == 3 and slot is not None:
                value, = self.host.store_read(slot, 1)
                answer = 1 << 31 | value << 15
            self.host.put(0, answer)
        else:
            if self.op == 0:
                self.reg = word
            elif self.op == 1 and self.reg == 0xa010:
                self.host.store_write(1, [word])
            self.op = None
