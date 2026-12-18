"""Single-drop, externally powered 1-Wire register and scratchpad targets.

One machine handles reset, presence and all bit deadlines. Service poll()
between bytes. Writes and responses use the store, one word per byte.
The supported commands use Match ROM and end with a new reset.
"""
from ..asm import assemble_one
from ..host import SMConfig
from .onewire_device import crc8

PROGRAM = """
.program slots
public watch:
    jmp pin watch
    wait 1 pin 0
    jmp watch
public reset:
    wait 1 pin 0
    set x, 1
    mov isr, x
    in null, 8
    push [25]
    set pindirs, 1 [29]
    nop [29]
    nop [29]
    nop [29]
    set pindirs, 0
.wrap_target
    pull
    set x, 7
slot:
    jmp pin slot
    out pindirs, 1 [23]
    in pins, 1
    nop [6]
    set pindirs, 0
    wait 1 pin 0
    jmp x-- slot
    push
.wrap
"""


class OneWireMemory:
    def __init__(self, host, rom, mhz):
        self.host, self.rom = host, rom
        self.request = bytearray()
        self.reply = bytearray()
        self.selected = False
        host.store_write(0, [0] * 256)
        p = assemble_one(PROGRAM)
        host.load_program(p, 0)
        c = SMConfig.for_program(p)
        c.set_clkdiv(mhz).set_in_pins(0).set_jmp_pin(0)
        c.set_out_pins(0, 1).set_set_pins(0, 1)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        c.set_watchdog(p.public["reset"], 7)
        host.sm_init(0, c)
        host.sm_set_pins(0, 0, 1)
        host.sm_set_pindirs(0, 0, 1)
        host.set_enabled(1)

    def poll(self):
        if self.host.rx_empty(0):
            return
        event = self.host.get(0)
        if event == 256:
            self.request.clear()
            self.reply.clear()
            self.selected = False
        elif self.reply:
            self.reply.pop(0)
        else:
            # The ISR collects bits on the left shift path, LSB first.
            self.request.append(int(f"{event:08b}"[::-1], 2))
            if len(self.request) == 9:
                self.selected = self.request == b"\x55" + self.rom
            elif self.selected:
                self._command(self.request[9:])
        self.host.put(0, self.reply[0] ^ 255 if self.reply else 0)

    def _command(self, p):
        store = self.host
        if self.rom[0] == 0x42:  # DS28EA00
            if p[0] == 0x4e and len(p) == 4:
                store.store_write(2, p[1:])
            if p == b"\xbe":
                self.reply.extend([0x50, 5])  # power-up temperature
                self.reply.extend(store.store_read(2, 3))
                self.reply.extend([255, 12, 16])
                self.reply.append(crc8(self.reply))
        elif self.rom[0] == 0x29:  # DS2408
            if len(p) >= 3 and p[2] == 0:
                addr = p[1]
                if p[0] == 0xcc and len(p) > 3 and 0x8b <= addr+len(p)-4 <= 0x8c:
                    store.store_write(addr+len(p)-4, [p[-1]])
                if p[0] == 0xf0 and len(p) == 3 and 0x8b <= addr <= 0x8c:
                    self.reply.extend(store.store_read(addr, 0x8d-addr))
        elif self.rom[0] == 0x23:  # DS2433, scratchpad only
            if p[0] == 15 and len(p) >= 4:
                end = (p[1] & 31) + len(p)-4
                if end < 32:
                    store.store_write(32, [p[1], p[2], end])
                    store.store_write(end, [p[-1]])
            if p == b"\xaa":
                addr, high, end = store.store_read(32, 3)
                self.reply.extend([addr, high, end])
                self.reply.extend(store.store_read(addr & 31, end-(addr & 31)+1))
