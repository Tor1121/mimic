"""Selected I2C device operations, SDA0/SCL1. Use with i2c_target.pio.
Service poll() during transactions, including the low period after the
read address ACK. The store holds one word per register. All writable
state is volatile. Only the register widths and commands below are served.
"""
from ..asm import assemble_one
from .i2c_target import I2CTarget


# Request a byte from the host after the address ACK and each data ACK.
# This avoids preloading stale data when a write changes the pointer.
ANSWER = """
.program serve
    wait 1 irq 5
byte:
    push
    pull
    set x, 7
bit:
    out pindirs, 1
    wait 1 pin 1
    wait 0 pin 1
    jmp x-- bit
    set pindirs, 0
    wait 1 pin 1
    jmp pin 0
    wait 0 pin 1
    jmp byte
"""

# Address, bytes per register and initial values for the exercised fields.
# The observed MXC6225XU board uses 2A as the write byte.
PROFILES = {
    "MXC6225XU": (0x15, 1, {0: 37, 1: 54}),
    "XFP": (0x50, 1, {0: 6, 1: 0}),
    "MLX90614": (0x5a, 2, {7: 0x3ad2}),
    "ADS1115": (0x48, 2, {2: 0x8000}),
    "PCA9685": (0x40, 1, {8: 0}),
    "INA219": (0x40, 2, {5: 0}),
    "TMP117": (0x48, 2, {2: 0x6000}),
    "PCA9548A": (0x70, 1, {0: 0}),
    "LPS22HB": (0x5c, 1, {12: 0, 13: 0}),
    "HDC1080": (0x40, 2, {2: 0x1000}),
    "DAC7571": (0x4c, 2, {0: 0}),
    "LP5012": (0x14, 1, {4: 0}),
}


def pec(data):
    result = 0
    for b in data:
        result ^= b
        for _ in range(8):
            result = ((result << 1) ^ (7 if result & 128 else 0)) & 255
    return result


class RegisterDevice:
    def __init__(self, host, programs, name):
        self.host, self.name = host, name
        self.address, self.size, initial = PROFILES[name]
        for address, value in initial.items():
            host.store_write(address, [value])
        self.reg = 0
        self.pending = bytearray()
        self.reply = bytearray()
        self.bus = I2CTarget(host, dict(programs, i2c_answer=assemble_one(ANSWER)), 0, self.address)

    def _write(self, data):
        if self.name in ("PCA9548A", "DAC7571"):
            self.pending.extend(data)  # no pointer byte
            return
        for b in data:
            if not self.pending:
                self.reg = b
                self.pending.append(b)
                continue
            self.pending.append(b)
            if len(self.pending) == self.size + 1:
                value = int.from_bytes(self.pending[1:], "big")
                readonly = self.name in ("MLX90614", "MXC6225XU") or (
                    self.name == "XFP" and self.reg == 0)
                if not readonly and self.reg in PROFILES[self.name][2]:
                    self.host.store_write(self.reg, [value])
                self.pending[1:] = b""
                if self.name == "LPS22HB":
                    self.reg += 1

    def _read(self):
        if not self.reply:
            value, = self.host.store_read(self.reg, 1)
            if self.name == "MLX90614":
                self.reply.extend(value.to_bytes(2, "little"))
                self.reply.append(pec(bytes([self.address*2, self.reg, self.address*2+1]) + self.reply))
            else:
                self.reply.extend(value.to_bytes(self.size, "big"))
            if self.name in ("MXC6225XU", "XFP", "LPS22HB"):
                self.reg += 1
        return self.reply.pop(0)

    def poll(self):
        self._write(self.bus.received())
        if not self.host.rx_empty(self.bus.answer):
            self.host.get(self.bus.answer)
            self.bus.queue([self._read()])
        if self.bus.stopped():
            if self.name in ("PCA9548A", "DAC7571") and len(self.pending) == self.size:
                self.host.store_write(0, [int.from_bytes(self.pending, "big")])
            self.pending.clear()
            self.reply.clear()
