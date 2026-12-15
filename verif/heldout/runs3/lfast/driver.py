"""Low-speed LFAST on a 40 MHz Mimic, using assembled lfast.pio programs.

AN5134 leaves header values to the device manuals. Supply raw headers and
payloads, including any SIPI fields. No SIPI encoding or CRC is inferred.
"""
from mimic import regs
from mimic.host import SMConfig

SYNC = 0xA84B


def _output(host, sm, prog, pin, stream=False):
    host.load_program(prog, sm)
    cfg = SMConfig.for_program(prog)
    cfg.set_out_pins(pin, 1).set_set_pins(pin, 1)
    cfg.set_out_shift(False, stream, 16 if stream else 32)
    cfg.set_clkdiv(1)
    host.sm_init(sm, cfg)
    host.sm_set_pins(sm, 0, 1 << pin)
    host.sm_set_pindirs(sm, 1 << pin, 1 << pin)


class LfastTx:
    """Owns STREAM_TX and store space starting at zero. No host timing
    requirement once a batch has been submitted. Use a shared clock source
    with the peer. The program sends a digital level to an external driver.
    """

    def __init__(self, host, programs, pin=12, sm=0):
        self.host, self.sm = host, sm
        _output(host, sm, programs["lfast_tx"], pin, stream=True)
        host.set_enabled(1 << sm)

    def send(self, frames):
        """Queue (header byte, payload bytes) pairs, returning after launch.

        The caller must match each header to its payload size. A later batch
        can reuse the store as soon as the previous stream has entered TX.
        """
        words = []
        for header, payload in frames:
            if len(payload) not in (1, 4, 8, 12, 36):
                raise ValueError("expected ICLC or a Figure 2 payload length")
            body = bytes([header]) + payload
            words.extend((16 + 8 * len(body) - 1, SYNC))
            if len(body) % 2:
                body += b"\0"  # never clocked out
            words.extend(int.from_bytes(body[i:i + 2], "big") for i in range(0, len(body), 2))
        if not 0 < len(words) < 1024:
            raise ValueError("batch must occupy 1..1023 store words")
        if self.host.stream_left()[1]:
            raise RuntimeError("TX stream still running")
        self.host.store_write(0, words)
        self.host.stream_tx(self.sm, 0, len(words))


class PingSlave:
    """Listen for one-byte controls and respond to ping without host action.

    Uses SM1..3 and IRQ0. Assumes an enabled transmitter, synchronous clocks,
    idle low, and a quiet link at startup. Table 13 specifies the trigger but
    leaves the reply contents open, so both reply bytes come from the caller.
    """

    def __init__(self, host, programs, header, reply_header, reply_data,
                 rx=12, tx=13, refclk=14):
        self.host = host
        request = (SYNC << 16) | int.from_bytes(bytes([header, 0]), "big")
        reply = (SYNC << 16) | int.from_bytes(bytes([reply_header, reply_data]), "big")
        prog = programs["lfast_listen"]
        host.load_program(prog, 1)
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(rx).set_jmp_pin(rx).set_in_shift(False, False, 32)
        cfg.set_clkdiv(1)
        host.sm_init(1, cfg)
        _output(host, 2, programs["lfast_reply"], tx)
        _output(host, 3, programs["lfast_refclk"], refclk)
        host.bus.write(regs.IRQ, 1)
        host.put(1, request)
        host.put(2, reply)
        host.enable_in_sync(0b1110)

    def received(self):
        """Drain recorded (header, data) pairs with good sync and stop."""
        frames = []
        while not self.host.rx_empty(1):
            word = self.host.get(1)
            if word >> 16 == SYNC:
                frames.append(((word >> 8) & 255, word & 255))
        return frames
