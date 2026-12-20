"""Two simultaneous Modbus RTU inputs. One CRC runs as a program."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.drivers.modbus import ModbusRx
from mimic.host import SMConfig


def programs():
    return assemble(Path(__file__).with_name("second.pio").read_text())


def settings(program, pin, div, *, capture):
    cfg = SMConfig.for_program(program)
    cfg.set_in_pins(pin).set_jmp_pin(pin)
    cfg.set_in_shift(True, capture, 8 if capture else 32)
    cfg.set_out_shift(True, False, 32)
    cfg.set_fifo_join("rx").set_clkdiv(div)
    cfg.set_watchdog(program.public["end"], 10)
    return cfg


class TwoLines:
    """Two inputs at the same bit rate. Start after reset with both lines idle."""
    def __init__(self, host, examples, first=4, second=5, cycles=2500):
        if not (0 <= first < 16 and 0 <= second < 16 and first != second):
            raise ValueError("Use two different input pads")
        if not isinstance(cycles, int) or not 32 <= cycles <= 8 * 65535:
            raise ValueError("Supply 32 to 524280 clocks per bit")
        self.host = host
        self.data = bytearray()
        self.frames = []
        self.checks = []
        self.failed = False
        left = assemble((examples / "modbus_rx.pio").read_text())["modbus_rx"]
        self.first = ModbusRx(host, 0, left, first, cycles / 8)
        code = programs()
        for sm, name in [(1, "second_crc"), (2, "second_bytes")]:
            prog = code[name]
            host.load_program(prog, sm)
            cfg = settings(prog, second, cycles / 32, capture=sm == 2)
            host.sm_init(sm, cfg, initial_pc=prog.public["start"])
        host.clkdiv_restart(0b110)
        host.set_enabled(0b110)

    def poll(self):
        """Collect (body, good) lists. An overrun invalidates the whole session."""
        if self.failed:
            raise RuntimeError("Reset both receivers after an overrun")
        host = self.host
        first = self.first.poll()
        while not host.rx_empty(1):
            self.checks.append(host.get(1))
        while not host.rx_empty(2):
            word = host.get(2)
            if word == 0xFFFFFFFF:
                self.frames.append(bytes(self.data))
                self.data.clear()
            else:
                self.data.append(word >> 24)
        if host.bus.read(regs.FDEBUG) & (7 << regs.FDEBUG_RXSTALL_LSB):
            self.failed = True
            raise BufferError("A receive queue filled up")
        second = []
        while self.frames and self.checks:
            raw = self.frames.pop(0)
            valid = self.checks.pop(0) == 0
            second.append((raw[:-2], valid))
        return first, second
