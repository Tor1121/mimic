"""AUD (Renesas SH7058 hardware manual, section 20): what the host does for
the programs in aud.pio.

Branch trace mode (section 20.3), the mode sigrok's `aud` decoder reads:
`AudTrace` and `AudTx` send, `AudRx` listens. RAM monitor mode (section
20.4), which no decoder judged: `AudMonitor` asks, `AudRam` answers.

The two that send:

`AudTrace`: three machines in a row (aud_dup, aud_cmp, aud_tx) joined by
FIFO links. The host writes the 32-bit destination address of each branch
and nothing else; the chip compares it with the address before, chooses
how many bits to send, and sends them.

`AudTx`: aud_tx alone on one machine. The host does the comparison of
section 20.3 itself (`Compressor`, below) and writes two words a branch.

Pads: AUDATA0..3 on four pads in a row from `data`, AUDCK on `ck` and
AUDSYNC on `ck + 1`. AUDCK is the chip clock divided by 2 * divider (two
ticks an AUDCK cycle): 20 MHz from a 40 MHz clock at divider 1."""
import pathlib

from mimic.asm import assemble
from mimic.host import SMConfig

HERE = pathlib.Path(__file__).resolve().parent
PROGRAMS = assemble((HERE / "aud.pio").read_text())

IDLE = 0b0011                               # AUDATA with nothing to report
HEADER = {4: 0b1000, 8: 0b1001, 16: 0b1010, 32: 0b1011}


def bits_to_send(before, address):
    """Section 20.3.2: the address is compared with the one output before
    it, and only what differs below the matching upper part is sent."""
    for bits in (4, 8, 16):
        if before >> bits == address >> bits:
            return bits
    return 32


class Compressor:
    """The comparison, on the host: for AudTx, and as the reference the
    test checks the chip's own comparison against."""

    def __init__(self):
        self.before = 0                     # "the initial value of the compared address is H'00000000"

    def __call__(self, address):
        bits = bits_to_send(self.before, address)
        self.before = address
        return bits


def _tx_config(prog, data, ck, clk_hz, audck_hz):
    c = SMConfig.for_program(prog)
    c.set_out_pins(data, 4).set_set_pins(data, 4).set_sideset_pins(ck)
    c.set_out_shift(True, False, 32)        # shift right: A3-A0 first
    c.set_mov_status(False, 2)              # STATUS is all-ones while fewer than two words wait
    c.set_clkdiv(clk_hz / (2 * audck_hz))   # two ticks an AUDCK cycle
    return c


def _start_pins(host, sm, data, ck):
    """Before the program runs: AUDATA 0011, AUDCK high, AUDSYNC high, and
    the six pads outputs."""
    mask = (0xF << data) | (3 << ck)
    host.sm_set_pins(sm, 2 << ck, 2 << ck)                  # AUDSYNC first: AUDCK never rises with it low
    host.sm_set_pins(sm, (IDLE << data) | (3 << ck), mask)
    host.sm_set_pindirs(sm, mask & 0xFF, mask & 0xFF)       # pads 8..15 are outputs anyway


class AudTx:
    """aud_tx alone on machine `sm`; the comparison is done here."""

    def __init__(self, host, sm=0, data=8, ck=12, clk_hz=40e6, audck_hz=20e6, prog=None):
        self.host, self.sm = host, sm
        self.prog = prog or PROGRAMS["aud_tx"]
        self.entry = {bits: self.prog.public["e%d" % bits] for bits in (4, 8, 16, 32)}
        self.bits = Compressor()
        host.load_program(self.prog, sm)
        host.sm_init(sm, _tx_config(self.prog, data, ck, clk_hz, audck_hz), initial_pc=self.prog.public["idle"])
        _start_pins(host, sm, data, ck)
        host.set_enabled(1 << sm)

    def branch(self, address, bits=None):
        """Report a branch to `address`. `bits` forces a size (4, 8, 16 or
        32) instead of the one the comparison gives."""
        chosen = self.bits(address)
        while self.host.tx_level(self.sm) > 2:              # room for both words
            pass
        self.host.put(self.sm, self.entry[bits or chosen])
        self.host.put(self.sm, address & 0xFFFFFFFF)


class AudTrace:
    """The whole AUD on machines `sm`, `sm + 1`, `sm + 2`: the host writes
    destination addresses, the chip does the rest."""

    def __init__(self, host, sm=0, data=8, ck=12, clk_hz=40e6, audck_hz=20e6, progs=None):
        progs = progs or PROGRAMS
        self.host, self.sm = host, sm
        dup, cmp_, tx = sm, sm + 1, sm + 2
        e = progs["aud_tx"].public
        assert (e["e4"], e["e8"], e["e16"], e["e32"]) == (0, 3, 6, 9), "aud_cmp has these four numbers in it"

        host.load_program(progs["aud_dup"], dup)
        host.sm_init(dup, SMConfig.for_program(progs["aud_dup"]))

        host.load_program(progs["aud_cmp"], cmp_)
        c = SMConfig.for_program(progs["aud_cmp"])
        c.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        c.set_tx_link()                                     # fed by aud_dup
        host.sm_init(cmp_, c)
        host.put(cmp_, 0)                                   # the first comparison is with H'00000000

        host.load_program(progs["aud_tx"], tx)
        c = _tx_config(progs["aud_tx"], data, ck, clk_hz, audck_hz)
        c.set_tx_link()                                     # fed by aud_cmp
        host.sm_init(tx, c, initial_pc=progs["aud_tx"].public["idle"])
        _start_pins(host, tx, data, ck)
        host.set_enabled(7 << sm)

    def branch(self, address):
        self.host.put_blocking(self.sm, address & 0xFFFFFFFF)


class AudRx:
    """aud_rx on machine `sm`: listens to somebody else's AUD pins (AUDATA0..3
    on `data`.., AUDCK on `data + 4`, AUDSYNC on `data + 5`) and returns the
    destination addresses in full; outputs cut short by a later branch
    (figure 20.3) are dropped. In the tests AUDCK is an eighth of the chip's
    clock (5 MHz at 40 MHz) when at least two cycles of 0011 lie between two
    addresses, and a sixteenth (2.5 MHz) when a header may follow the last
    unit of the address before at once."""

    def __init__(self, host, sm=3, data=8, prog=None):
        from mimic import regs as R
        self.host, self.sm = host, sm
        prog = prog or PROGRAMS["aud_rx"]
        assert (prog.public["slide"], prog.public["by_header"]) == (4, 24), "the header is used as a jump to these"
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(data).set_jmp_pin(data + 5)
        c.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        host.bus.write(R.PAD_IN_INV, 1 << (data + 5))      # `jmp pin` is "AUDSYNC is low"
        host.sm_init(sm, c, initial_pc=prog.public["hunt"])
        host.set_enabled(1 << sm)

    def addresses(self):
        out = []
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm))
        return out


# ---- RAM monitor mode (section 20.4): not read by sigrok's decoder ---------------
READY, BUS_ERROR, COMMAND_ERROR = 0b0001, 0b0100, 0b0010
SIZE = {8: 0b00, 16: 0b01, 32: 0b10}


class AudMonitor:
    """aud_mon: the tool. AUDATA0..3 on bidirectional pads from `data`,
    AUDCK on `data + 4`, AUDSYNC on `data + 5`, both driven by us."""

    def __init__(self, host, sm=0, data=0, clk_hz=40e6, audck_hz=2.5e6, prog=None):
        self.host, self.sm = host, sm
        prog = prog or PROGRAMS["aud_mon"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(data, 4).set_set_pins(data, 4).set_in_pins(data).set_sideset_pins(data + 4)
        c.set_out_shift(True, False, 32).set_in_shift(True, False, 32)
        c.set_clkdiv(clk_hz / (8 * audck_hz))               # eight ticks an AUDCK cycle
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 3 << (data + 4), 3 << (data + 4))
        host.sm_set_pindirs(sm, 3 << (data + 4), 0x3F << data)
        host.set_enabled(1 << sm)

    def _access(self, dir_, address, data, send, read):
        units = (dir_ << 4) | ((address & 0xFFFFFFFF) << 8) | (data << 40)     # spare bits, DIR, address, data
        self.host.put(self.sm, (send - 1) | (read << 16))
        for k in range(0, 4 * send, 32):
            self.host.put_blocking(self.sm, (units >> k) & 0xFFFFFFFF)
        flag = self.host.get_blocking(self.sm) >> 28
        value = None
        if read:
            value = self.host.get_blocking(self.sm) >> (32 - 4 * read)
        return flag, value

    def read(self, address, bits=8):
        """(Ready flag, value). The value means nothing unless the flag is 0001."""
        return self._access(0b1000 | SIZE[bits], address, 0, 10, bits // 4)

    def write(self, address, value, bits=8):
        """The Ready flag."""
        return self._access(0b1100 | SIZE[bits], address, value & ((1 << bits) - 1), 10 + bits // 4, 0)[0]


class AudRam:
    """aud_ram_in on machine `sm` and aud_ram_out on `sm + 1`: the
    microcontroller's side. `serve` is the host's part: it plays the memory
    (a dict from address to byte, big-endian like the SH7058)."""

    def __init__(self, host, sm=0, data=0, progs=None):
        progs = progs or PROGRAMS
        self.host, self.sm, self.memory = host, sm, {}
        host.load_program(progs["aud_ram_in"], sm)
        c = SMConfig.for_program(progs["aud_ram_in"])
        c.set_in_pins(data)
        c.set_in_shift(True, False, 32).set_out_shift(False, False, 32)
        host.sm_init(sm, c)
        host.load_program(progs["aud_ram_out"], sm + 1)
        c = SMConfig.for_program(progs["aud_ram_out"])
        c.set_out_pins(data, 4).set_set_pins(data, 4).set_in_pins(data)
        c.set_out_shift(True, False, 32)
        host.sm_init(sm + 1, c)
        host.set_enabled(3 << sm)

    def serve(self, think=None):
        """Answer one access if one has arrived. Returns (dir, address,
        value written or None, flag) or None. `think` is called before the
        answer is written: the tool sees Not ready for that long."""
        if self.host.rx_empty(self.sm):
            return None
        dir_ = self.host.get(self.sm) >> 28
        address = self.host.get_blocking(self.sm)
        size, write = dir_ & 3, bool(dir_ & 4)
        n = 1 << size                                        # bytes
        value = self.host.get_blocking(self.sm) >> (32 - 8 * n) if write and size != 3 else None
        flag, data, units = READY, 0, 0
        if not dir_ & 8 or size == 3:
            flag |= COMMAND_ERROR
        elif address % min(n, 4):                            # "word access to address 4n+1 or 4n+3", ...
            flag |= BUS_ERROR
        elif write:
            for k in range(n):
                self.memory[address + k] = (value >> (8 * (n - 1 - k))) & 0xFF
        else:
            data = sum(self.memory.get(address + k, 0xFF) << (8 * (n - 1 - k)) for k in range(n))
            units = 2 * n
        if think:
            think()
        self.host.put(self.sm + 1, data)
        self.host.put(self.sm + 1, flag | (units << 4))
        return dir_, address, value, flag
