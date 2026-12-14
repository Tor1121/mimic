"""Host side of sle44xx.pio at 40 MHz. Start with a reset Mimic."""
from mimic import regs
from mimic.host import SMConfig

CARD_IO, CLK, RST, IFD_IO = range(4)


class Reader:
    """Interface device on SM0. Power up the card before calling reset()."""

    def __init__(self, host, programs):
        self.host = host
        prog = programs["sle_ifd"]
        self.entry = prog.public
        cfg = SMConfig.for_program(prog)
        cfg.set_sideset_pins(CLK).set_set_pins(IFD_IO, 1).set_out_pins(IFD_IO, 1)
        cfg.set_in_pins(IFD_IO).set_jmp_pin(IFD_IO)
        cfg.set_in_shift(True, True, 8).set_out_shift(True, False, 32)
        cfg.set_clkdiv_int_frac(50)
        host.load_program(prog, 0)
        host.sm_init(0, cfg)
        outputs = (1 << CLK) | (1 << RST)
        host.sm_set_pins(0, 0, outputs | (1 << IFD_IO))
        host.sm_set_pindirs(0, outputs, outputs | (1 << IFD_IO))
        host.set_enabled(1)

    def _get(self):
        # Direct-bus polling every cycle would starve the store engine.
        for _ in range(1024):
            if not self.host.rx_empty(0):
                return self.host.get(0)
            self.host.bus.idle(256)
        raise TimeoutError("reader did not finish")

    def _receive(self, count):
        result = bytes(self._get() >> 24 for _ in range(count))
        self._get()  # completion after final falling edge
        return result

    def reset(self):
        self.host.put_blocking(0, self.entry["reset"])
        return self._receive(4)

    def command(self, control, address=0, data=0, *, length=None):
        """Send a table 1 or 2 command. Return bytes or processing clocks
        (including clock 0). A short processing time can indicate failure.
        For READ MAIN a shorter length ends with Break.
        The caller is responsible for card type and access prerequisites.
        """
        limits = {0x30: 255, 0x34: 255, 0x31: 255, 0x38: 255,
                  0x3C: 31, 0x39: 3, 0x33: 3}
        if control not in limits or not 0 <= address <= limits[control]:
            raise ValueError("invalid control or address")
        payload = int.from_bytes(bytes((control, address, data)), "little")
        count = {0x30: 256 - address, 0x34: 4, 0x31: 4}.get(control, 0)
        flag = 0 if count else 255
        if length is not None:
            if control != 0x30 or not 1 <= length <= count:
                raise ValueError("length must fit a main memory read")
            flag = int(length < count)
            count = length
        bits = count * 8 - 1 if count else 0
        self.host.put_blocking(0, (bits << 5) | self.entry["command"])
        self.host.put_blocking(0, (flag << 24) | (payload ^ 0xFFFFFF))
        if count:
            return self._receive(count)
        remaining = self._get()
        if remaining > 255:
            raise TimeoutError("card still busy")
        return 256 - remaining


def load_card(host, programs, memory):
    """SM1, SLE 4432 subset. Tie pad 0 to 3 with a pull-up for loop test."""
    if len(memory) != 256:
        raise ValueError("expected 256 bytes")
    prog = programs["sle_card"]
    cfg = SMConfig.for_program(prog)
    cfg.set_in_pins(CARD_IO).set_out_pins(CARD_IO, 1).set_sideset_pins(CARD_IO)
    cfg.set_set_pins(27, 5).set_jmp_pin(RST)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 8)
    cfg.set_wrap(0, 31)
    cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    host.load_program(prog, 1)
    host.sm_init(1, cfg)
    host.sm_set_pins(1, 0, 1 << CARD_IO)
    host.sm_set_pindirs(1, 0, 1 << CARD_IO)
    host.store_write(0, bytes(memory))
    # Section 2.1. A nibble can need an erase, a write, both or neither.
    host.store_write(256, [int(bool(new & ~old)) | (int(bool(old & ~new)) << 1)
                           for old in range(16) for new in range(16)])
    # Figures 7 and 8 count from clock 0. No change gets a short busy
    # indication here (the sheet gives no pulse count for that case).
    clocks = (3, 124, 124, 255)
    host.store_write(928, [clocks[lo | hi] - 2 for lo in range(4) for hi in range(4)])
    host.store_write(944, [0] * 4)  # all 32 protection bits programmed
    dispatch = [0] * 256
    dispatch[0x30] = prog.public["main"] | (256 << 5)
    dispatch[0x34] = prog.public["fixed"] | (944 << 5)
    dispatch[0x38] = prog.public["update"]
    dispatch[0x3C] = prog.public["update"]  # already protected, address 0..31
    host.store_write(512, dispatch)
    pages = ("sle_card", "sle_read", "sle_update", "sle_compare", "sle_busy")
    for page, name in enumerate(pages, 24):
        host.store_page(page, programs[name])
    host.look_up(1, writes=True)
    host.set_enabled(2)
