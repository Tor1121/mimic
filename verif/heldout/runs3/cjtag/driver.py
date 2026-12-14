"""cJTAG short connect and OScan1. Reserve both streams and the 1K store."""
from mimic.drivers.jtag import JtagMaster
from mimic.host import SMConfig


class Probe(JtagMaster):
    """Reuse the JTAG driver's TAP walks (reset, shift_ir, shift_dr).

    On enable, perform SEGGER's short connect and wait in OScan1.
    TCKC runs at clk / (10 * divider) within a burst. The target needs
    a keeper on TMSC. Start with idle pads and unused store streams.
    """

    def __init__(self, host, prog, sm=0, tckc=0, tmsc=1, divider=1):
        if not 0 <= tmsc < 8 or not 0 <= tckc < 8 or tckc == tmsc:
            raise ValueError("use distinct bidirectional pads")
        self.host, self.sm = host, sm
        self.divider = divider
        cfg = SMConfig.for_program(prog).set_clkdiv(divider)
        cfg.set_sideset_pins(tckc).set_set_pins(tmsc, 1)
        cfg.set_out_pins(tmsc, 1).set_in_pins(tmsc)
        cfg.set_out_shift(True, False, 32).set_in_shift(False, False, 32)
        host.set_enabled(1 << sm, False)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        mask = (1 << tckc) | (1 << tmsc)
        host.sm_set_pins(sm, 1 << tmsc, mask)
        host.sm_set_pindirs(sm, mask, mask)
        host.put(sm, 0x08C)  # OAC C, EC 8, check 0, low bit first
        host.set_enabled(1 << sm)

    def clock(self, cycles):
        """Exchange (TMS, TDI) pairs for TDO bits, with no padding clocks."""
        cycles = list(cycles)
        tdo = []
        # Six pairs + a four-bit count per TX word. One RX word per TX
        # word. Split the store evenly and pause only between packets.
        for start in range(0, len(cycles), 512 * 6):
            burst = cycles[start:start + 512 * 6]
            words = []
            for i in range(0, len(burst), 6):
                group = burst[i:i + 6]
                word = len(group) - 1
                for k, (tms, tdi) in enumerate(group):
                    if tms not in (0, 1) or tdi not in (0, 1):
                        raise ValueError("expected single bits")
                    word |= (tdi | (tms << 1)) << (4 + 2 * k)
                words.append(word)
            h = self.host
            h.store_write(0, words)
            h.stream_rx(self.sm, 512, len(words))
            h.stream_tx(self.sm, 0, len(words))
            # A direct bus poll can take just one system clock. Include
            # the initial connect and allow extra time for store access.
            limit = int((1000 + 30 * len(burst)) * self.divider)
            for _ in range(limit):
                if not h.stream_left(rx=True)[1]:
                    break
            else:
                raise TimeoutError("missing TDO words")
            for i, value in enumerate(h.store_read(512, len(words))):
                count = min(6, len(burst) - 6 * i)
                tdo.extend((value >> k) & 1 for k in reversed(range(count)))
        return tdo


class ScriptedTarget:
    """Answer up to 64 OScan1 packets after short connect at 4 MHz.

    TCKC on GPIO 0, external keeper on TMSC. Arm before the probe starts.
    The host supplies a TDO bit for every packet including TAP navigation.
    """

    def __init__(self, host, prog, tdo, sm=1, tmsc=2):
        if not 1 <= tmsc < 8 or len(tdo) not in (16, 32, 48, 64):
            raise ValueError("use TMSC on 1..7 and one to four groups of 16 packets")
        if any(b not in (0, 1) for b in tdo):
            raise ValueError("expected TDO bits")
        self.host, self.sm, self.count = host, sm, len(tdo)
        host.set_enabled(1 << sm, False)
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog).set_jmp_pin(tmsc)
        cfg.set_in_pins(tmsc).set_set_pins(tmsc, 1).set_out_pins(tmsc, 1)
        cfg.set_in_shift(False, True, 32).set_out_shift(True, True, 32)
        host.sm_init(sm, cfg)
        host.sm_set_pindirs(sm, 0, 1 << tmsc)
        host.put(sm, 0b0011_0001_0000)  # activation as shifted in from the right
        for i in range(0, len(tdo), 32):
            host.put(sm, sum(b << k for k, b in enumerate(tdo[i:i + 32])))
        host.set_enabled(1 << sm)

    def received(self):
        """Read back (TMS, TDI) pairs after the last clock."""
        pairs = []
        for _ in range(self.count // 16):
            word = self.host.get_blocking(self.sm)
            for k in range(30, -1, -2):
                pairs.append(((word >> k) & 1, 1 ^ ((word >> (k + 1)) & 1)))
        return pairs
