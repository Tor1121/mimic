"""Use each machine as an independent CRC-16/MODBUS monitor."""
from mimic import regs
from twolines import programs, settings


class Monitors:
    """Take just the final remainder for each frame on up to four lines."""
    def __init__(self, host, lines):
        specs = list(lines)
        if not 1 <= len(specs) <= 4:
            raise ValueError("Use one to four lines")
        if len({p for p, _ in specs}) != len(specs):
            raise ValueError("Give each receiver its own pad")
        for pad, clocks in specs:
            if not 0 <= pad < 16 or not isinstance(clocks, int) or not 32 <= clocks <= 32 * 65535:
                raise ValueError("Check the receive pad and number of clocks per bit")
        self.host = host
        self.count = len(specs)
        self.mask = (1 << self.count) - 1
        self.failed = False
        program = programs()["second_crc"]
        for sm, (pin, clocks) in enumerate(specs):
            host.load_program(program, sm)
            cfg = settings(program, pin, clocks / 32, capture=False)
            host.sm_init(sm, cfg, initial_pc=program.public["start"])
        host.clkdiv_restart(self.mask)
        host.set_enabled(self.mask)

    def poll(self):
        """Remainders by line, in arrival order. Zero means the check passed."""
        if self.failed:
            raise RuntimeError("Reset the monitors after an overrun")
        result = [[] for _ in range(self.count)]
        for sm, row in enumerate(result):
            while not self.host.rx_empty(sm):
                row.append(self.host.get(sm))
        if self.host.bus.read(regs.FDEBUG) & (self.mask << regs.FDEBUG_RXSTALL_LSB):
            self.failed = True
            raise BufferError("The monitor missed a frame")
        return result
