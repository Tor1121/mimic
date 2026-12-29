"""A low-speed or full-speed USB device: host driver for sw/examples/usb_device.pio.

The four state machines answer the bus by themselves (ACK, NAK, data with
its CRC); this side only reads the requests that arrived and queues the
packets to send, as slowly as it likes. `UsbDevice` is the four machines;
`Control` on top of it answers the standard requests of an enumeration."""
import struct

from .. import isa
from .. import regs as R
from ..host import SMConfig, _check

SYNC = 0x80
_RX_READY = 3     # The last word is a checked token.
_LS_SETUP = 5     # A checked low-speed SETUP is waiting for the host.
PID = {"OUT": 0xE1, "IN": 0x69, "SETUP": 0x2D, "DATA0": 0xC3, "DATA1": 0x4B, "ACK": 0xD2, "NAK": 0x5A, "STALL": 0x1E}


def crc5(value, nbits=11):
    """CRC5 of a token's address and endpoint, as the five bits on the wire
    (first bit in bit 0)."""
    reg = 0x1F
    for i in range(nbits):
        top = (reg >> 4) & 1
        reg = (reg << 1) & 0x1F
        if top ^ ((value >> i) & 1):
            reg ^= 0x05
    reg ^= 0x1F
    return sum(((reg >> (4 - i)) & 1) << i for i in range(5))


def token_word(name, addr, endp=0):
    """A whole token (sync, identifier, address, endpoint, CRC5) as it sits
    in a state machine's ISR after 32 right shifts."""
    if name not in ("IN", "OUT", "SETUP"):
        raise ValueError("USB token must be IN, OUT or SETUP")
    _check(addr, 127, "USB address")
    _check(endp, 15, "USB endpoint")
    body = addr | (endp << 7)
    return SYNC | (PID[name] << 8) | (body << 16) | (crc5(body) << 27)


def _withdraw_completion(p, words):
    # On a SETUP or OUT for us, clear READY before any data can arrive.
    # Wrap instead of jumping to 0. The second comparison, beyond the
    # wrap, can still jump back to 7. This costs no additional ticks.
    if (p.wrap_target or words[9:11] != [isa.encode_irq(True, False, 6),
                                        isa.encode_jmp(isa.JMP_ALWAYS, 0)]):
        raise ValueError("expected usb_device.pio token loop")
    words[10] = isa.encode_irq(True, False, _RX_READY)
    return 10


def _low_speed_programs(progs):
    """Publish only after the token. Keep the caller's PIO programs intact."""
    from ..program import Program

    result = dict(progs)
    for name in ("usb_token", "usb_data"):
        p = progs[name]
        words = list(p.instructions)
        if name == "usb_token":
            wrap = _withdraw_completion(p, words)
        else:
            if p.wrap != len(words) - 1 or len(words) > 27 or words[-1] != isa.encode_push():
                raise ValueError("expected usb_device.pio data push")
            # After PUSH the checked token is still in OSR. Bit 2 of
            # its PID, after the eight sync bits, is 1 for SETUP (2D)
            # and 0 for OUT (E1). Remember a SETUP even if a status OUT
            # arrives before the host has read the four FIFO words.
            words.extend([isa.encode_out(isa.OUT_NULL, 10),
                          isa.encode_out(isa.OUT_X, 1),
                          isa.encode_jmp(isa.JMP_NOT_X, len(words) + 4),
                          isa.encode_irq(False, False, _LS_SETUP),
                          isa.encode_irq(False, False, _RX_READY)])
            wrap = len(words) - 1
        result[name] = Program(p.name, words, p.origin, p.wrap_target, wrap,
                               p.sideset_size, p.sideset_opt, p.sideset_pindirs, p.public)
    return result


def _full_speed_programs(progs):
    """At four clocks per bit, sample with waits and instruction delays.

    A divider of two can add a tick when an edge arrives one clock early.
    Instead tick every clock, lock to the first sync edge with WAIT, then
    count clocks for the short tokens. The handshake already runs at four
    ticks per bit. Keep the supplied programs intact for other devices.
    """
    from ..program import Program

    result = dict(progs)
    result["usb_data"] = _data_receiver()
    for name in ("usb_token", "usb_in"):
        p = progs[name]
        first = p.public.get("idle", p.wrap_target)
        words = list(p.instructions)
        if p.wrap != len(words) - 1:
            raise ValueError("expected usb_device.pio wrap")
        if words[first:first + 3] != [isa.encode_wait(1, isa.WAIT_PIN, 0),
                                      isa.encode_in(isa.SRC_PINS, 1),
                                      isa.encode_wait(0, isa.WAIT_PIN, 0)]:
            raise ValueError("expected usb_device.pio sync sequence")
        wrap = p.wrap
        if name == "usb_token":
            _withdraw_completion(p, words)
            if len(words) != 17 or words[6] != isa.encode_jmp(isa.JMP_X_NE_Y, 11):
                raise ValueError("expected usb_device.pio second comparison")
        else:
            # The 32 slots are full. With three side-set bits a SET can
            # last only four clocks. Drop the tail of the last FIFO word
            # during the second four clocks of SE0, before driving idle.
            end = [isa.encode_set(isa.SET_PINS, 0, 3), isa.encode_set(isa.SET_PINS, 2, 1),
                   isa.encode_set(isa.SET_PINDIRS, 0), isa.encode_out(isa.OUT_NULL, 32)]
            if words[first - 5:first - 1] != end:
                raise ValueError("expected usb_device.pio end of packet")
            words[first - 5:first - 1] = [isa.encode_set(isa.SET_PINS, 0, 1),
                                          isa.encode_out(isa.OUT_NULL, 32, 1), end[1], end[2]]
        # Double the duration of each instruction outside the new loop.
        mask = 31 >> p.sideset_size
        for i, word in enumerate(words):
            if not first <= i < first + 5:
                delay = (word >> 8) & mask
                if 2 * delay + 1 > mask:
                    raise ValueError("full-speed delay does not fit")
                words[i] = word + ((delay + 1) << 8)
        # Test the line one and two clocks after each IN. Both exits lead to
        # MOV X, ISR. The coder ignores any sample taken during SE0.
        words[first:first + 5] = [
            isa.encode_wait(1, isa.WAIT_PIN, 0, 1),
            isa.encode_in(isa.SRC_PINS, 1),
            isa.encode_jmp(isa.JMP_PIN, first + 4),
            isa.encode_jmp(isa.JMP_ALWAYS, first + 5),
            isa.encode_jmp(isa.JMP_PIN, first + 1, 1),
        ]
        if name == "usb_token":
            # After handing over a token, watch the following DATA packet
            # every clock. From the first synchronised SE0 (t=0), IRQ1
            # is high at t=2..7. SM1 reaches WAIT at t=2..5, so even
            # the last arrival sees three stalls. Only SM1 requests an
            # ACK (IRQ0), after checking CRC, well after this pulse.
            # Jump past the second comparison, now one slot higher.
            words.insert(11, isa.encode_jmp(isa.JMP_ALWAYS, 18))
            words[6] = isa.encode_jmp(isa.JMP_X_NE_Y, 12, 1)
            words.extend([isa.encode_wait(1, isa.WAIT_PIN, 0),
                          isa.encode_wait(0, isa.WAIT_GPIO, R.VPIN_LINE),
                          isa.encode_irq(False, False, 1, 5),
                          isa.encode_irq(True, False, 1)])
            wrap = len(words) - 1
        result[name] = Program(p.name, words, p.origin, p.wrap_target, wrap,
                               p.sideset_size, p.sideset_opt, p.sideset_pindirs, p.public)
    return result


def _data_receiver():
    """A four-clock receiver. PIN_MATCH is D− delayed by one clock.

    After each IN, two jumps see D− at the sample and one clock later.
    If these differ, a transition has come early. Skip WAIT and take the
    next sample three clocks after this one. Usually they agree and the
    next sample is four clocks later. Neither path adds an IN for a
    stuff bit. The line coder removes stuffing before shifting and CRC.

    WAIT for IRQ1 low stalls on the stretched SE0. Three consecutive stalls go
    to address 24. X distinguishes idle and bad CRC from packet reception.
    Y distinguishes traffic for us from packets to skip. The loops end
    with X = all ones. Only the successful PUSH at 31 reaches 0.
    """
    from ..program import Program
    from ..isa import (encode_irq, encode_wait, encode_mov, encode_set, encode_in, encode_jmp, encode_push,
                       encode_pull, WAIT_GPIO, WAIT_PIN, MOVD_X, MOVD_Y, MOVD_ISR,
                       MOV_OP_NONE, MOV_OP_INVERT, SRC_NULL, SRC_PINS, SRC_STATUS, SRC_OSR,
                       SET_X, JMP_NOT_X, JMP_NOT_Y, JMP_X_DEC, JMP_PIN)

    # Optional side-set uses the upper four bits of the delay field.
    crc_off = 16
    crc_b = 16 | (5 << 1)
    words = [
        encode_irq(False, False, _RX_READY),                    # 0  publish the token
        encode_wait(0, WAIT_GPIO, R.VPIN_LINE),                 # 1  skip to SE0
        encode_mov(MOVD_X, MOV_OP_NONE, SRC_NULL),
        encode_irq(False, False, 4),
        encode_wait(1, WAIT_PIN, 0),                            # 4  sync
        # Clear ISR before the first sample. Even ignored packets
        # would otherwise accumulate bits and fill the receive FIFO.
        # A truncated data packet may have left it one bit from full.
        encode_mov(MOVD_ISR, MOV_OP_NONE, SRC_NULL, crc_off | 1),
        # Count one extra pair of clocks instead of sampling a discarded
        # sync bit. This frees a slot without moving the PID loop.
        encode_set(SET_X, 14, 1),
        encode_jmp(JMP_X_DEC, 7, 1),
        encode_mov(MOVD_Y, MOV_OP_INVERT, SRC_STATUS, 1),
        encode_jmp(JMP_NOT_Y, 1, 1),
        # In both DATA0 and DATA1 the first edge after SYNC falls at
        # bit 10. Sample bits 10..15 and discard the identifier. Keep
        # the token in OSR until the payload passes its CRC check.
        encode_wait(0, WAIT_PIN, 0),                            # 10
        encode_set(SET_X, 3),
        encode_in(SRC_PINS, 1, 1),
        encode_jmp(JMP_X_DEC, 12, 1),
        encode_in(SRC_PINS, 1, 1),
        encode_pull(False, True, 1),
        encode_in(SRC_PINS, 1, 1),
        encode_mov(MOVD_ISR, MOV_OP_NONE, SRC_NULL, crc_b),
        encode_jmp(isa.JMP_ALWAYS, 20),
        # If the sample was high and D− fell, fall through to IN.
        # If it was low and D− rose, jump straight back to IN.
        encode_jmp(JMP_PIN, 23),                               # 19 was high
        encode_in(SRC_PINS, 1),                                # 20 sample
        encode_jmp(JMP_PIN, 19),                               # 21 D- at sample
        encode_jmp(JMP_PIN, 20),                               # 22 was low
        encode_wait(0, isa.WAIT_IRQ, 1),                       # 23 wrap
        encode_jmp(JMP_NOT_X, 4),                              # 24 watchdog
        encode_jmp(JMP_NOT_Y, 1),
        encode_mov(MOVD_X, MOV_OP_NONE, SRC_NULL),
        encode_wait(1, WAIT_GPIO, R.VPIN_CRC_OK),
        # Request first. SM3 consumes IRQ0 on the next clock and
        # reads IRQ1 no earlier than the clock after that.
        encode_irq(False, False, 0),
        encode_irq(False, False, 1),
        encode_mov(MOVD_ISR, MOV_OP_NONE, SRC_OSR),
        encode_push(),
    ]
    return Program("usb_data", words, -1, 20, 23, 4, True, False, {"start": 2, "watchdog": 24})


def _track_acks(progs, input_base):
    """Let the handshake machine listen for one packet after each IN reply.

    SM2 signals SM3 in the last two clocks of J. This costs two slots.
    Keep the original retry loop with one line test per bit. This
    optional mode needs four SE0 samples for IN at all phases.
    """
    from ..program import Program
    from ..isa import (encode_irq, encode_wait, encode_mov, encode_set, encode_in, encode_jmp,
                       encode_out, encode_peek, WAIT_PIN, WAIT_IRQ, MOVD_X, MOVD_ISR, MOVD_OSR,
                       MOV_OP_NONE, MOV_OP_INVERT, SRC_NULL, SRC_PINS, SRC_STATUS, SRC_Y,
                       SRC_ISR, SET_X, SET_PINS, SET_PINDIRS, OUT_NULL, OUT_PINS, OUT_X,
                       JMP_ALWAYS, JMP_NOT_X, JMP_X_DEC, JMP_X_NE_Y, JMP_PIN)

    p = progs["usb_in"]
    words = p.instructions
    if (p.public["start"] != 22 or words[19] != encode_set(SET_PINS, 2, 3)
            or words[28] != encode_jmp(JMP_X_NE_Y, 22, 1)):
        raise ValueError("expected usb_device.pio IN token loop")
    words[19:25] = [encode_set(SET_PINS, 2, 1), encode_irq(False, False, 5),
                    encode_irq(False, False, 0), words[20], words[21], encode_wait(1, WAIT_PIN, 0, 1)]
    words[25:27] = [encode_in(SRC_PINS, 1, 1), encode_jmp(JMP_PIN, 25, 1)]
    words[28] = encode_jmp(JMP_X_NE_Y, 24, 1)
    p.wrap_target = p.public["start"] = 24

    # WAIT for a response times out after 44 clocks. Either waiting
    # instruction can restart at zero without disturbing a register.
    # Seventeen samples must yield sixteen shifts. SE0 drops the last
    # sample, leaving exactly sixteen ones below SYNC and ACK in ISR.
    words = [
        encode_wait(1, WAIT_IRQ, 0),
        encode_mov(MOVD_X, MOV_OP_NONE, SRC_STATUS),            # IRQ5
        encode_jmp(JMP_NOT_X, 13),
        encode_irq(True, False, 5),
        encode_mov(MOVD_ISR, MOV_OP_INVERT, SRC_NULL),
        encode_wait(1, WAIT_PIN, 0),
        encode_set(SET_X, 16),
        encode_in(SRC_PINS, 1, 2),
        encode_jmp(JMP_X_DEC, 7),
        encode_mov(MOVD_X, MOV_OP_NONE, SRC_ISR),
        encode_jmp(JMP_X_NE_Y, 0),
        encode_irq(False, False, 2),                          # host ACK
        encode_jmp(JMP_ALWAYS, 0),
        encode_mov(MOVD_OSR, MOV_OP_NONE, SRC_PINS),           # 13 send a handshake
        encode_out(OUT_NULL, (R.VPIN_IRQ_LSB + 6 - input_base) % 32),
        encode_out(OUT_X, 1),                                 # STALL
        encode_jmp(JMP_PIN, 28),                              # IRQ1 asks for ACK
        encode_peek(),                                        # NAK, then STALL
        encode_jmp(JMP_NOT_X, 20),
        encode_out(OUT_NULL, 16),
        encode_set(SET_X, 15),
        encode_set(SET_PINDIRS, 3, 1),
        encode_out(OUT_PINS, 1, 1),
        encode_jmp(JMP_X_DEC, 22, 1),
        encode_set(SET_PINS, 0, 7),
        encode_set(SET_PINS, 2, 3),
        encode_set(SET_PINDIRS, 0),
        encode_irq(True, False, 1),                           # wrap to 0
        encode_mov(MOVD_OSR, MOV_OP_NONE, SRC_Y),              # 28 ACK
        encode_out(OUT_NULL, 16),
        encode_jmp(JMP_ALWAYS, 20),
    ]
    progs["usb_hs"] = Program("usb_hs", words, wrap=27)


def _registered_programs(original, progs, full, retry):
    """Retiming for PIN_MATCH. Only edit private copies of the programs."""
    from ..isa import (encode_wait, encode_in, encode_jmp, encode_irq, encode_set,
                       WAIT_PIN, WAIT_GPIO, SRC_PINS, JMP_PIN, JMP_ALWAYS)

    # SM2 uses the registered lower pad. A virtual input has no output
    # enable, so EDGESYNC would follow our own transmission. Use four
    # fixed ticks per bit, including at low speed.
    if not full:
        progs["usb_in"] = _full_speed_programs(original)["usb_in"]
    reply = progs["usb_in"]
    start = reply.public["start"]
    w = reply.instructions
    w[start:start+3] = [encode_wait(1, WAIT_PIN, 0),
                        encode_in(SRC_PINS, 1, 2),
                        encode_jmp(JMP_PIN, start+1)]
    if retry:
        # Sample host ACK one tick earlier too.
        progs["usb_hs"].instructions[5:7] = [
            encode_set(isa.SET_X, 16), encode_wait(1, WAIT_PIN, 0)]
    elif full:
        w[start+3] = encode_jmp(JMP_ALWAYS, start+5)

    # SM1 samples the complementary wire. Its next IN pin reads a
    # constant one so a split cannot reset the stuffing count mid-byte.
    # Use the real pair (JMP PIN) to find packet ends.
    sync = encode_wait(1, WAIT_GPIO, R.VPIN_MATCH)
    data = progs["usb_data"].instructions
    token = progs["usb_token"]
    if not full:
        # Use the same guarded input for stuffed SETUP/OUT addresses.
        # Keep edge locking. Clear ISR in SYNC after bit 2 (three
        # leading zeroes), then sample bit 3 through the end.
        t = token.instructions
        t[0] = sync
        t[2] = encode_wait(1, WAIT_PIN, 0)
        t[4] = encode_jmp(JMP_ALWAYS, 17)
        t.extend([t[3], isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_NULL),
                  t[3], encode_jmp(JMP_PIN, 19), encode_jmp(JMP_ALWAYS, 5)])
        data[1] = sync
        data[3] = encode_wait(1, WAIT_PIN, 0)
        # Check for two lows in SM2. Both paths take four ticks. The
        # continuation at 31 is outside wrap so NAK returns to WAIT.
        w[23:] = [encode_in(SRC_PINS, 1), encode_jmp(JMP_PIN, 31),
                  encode_jmp(JMP_PIN, 23, 1)] + w[27:] + [encode_jmp(JMP_ALWAYS, 23, 1)]
        reply.wrap = 30
        return

    # SM0 also uses the guarded upper input. Consume the first two
    # SYNC zeros and discard them. Shift the other 30 bits into a
    # cleared ISR, allowing one additional wire bit for stuffing in
    # an OUT/SETUP token. A short packet wraps from 22 to 30.
    w = token.instructions
    w[:5] = [encode_set(isa.SET_X, 29), sync, encode_wait(1, WAIT_PIN, 0),
             encode_in(SRC_PINS, 1), encode_jmp(JMP_ALWAYS, 18)]
    w[11] = encode_jmp(JMP_ALWAYS, 0)
    w[18:] = [
        isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_NULL),
        encode_wait(0, WAIT_PIN, 0),
        encode_in(SRC_PINS, 1),                     # 20
        encode_jmp(JMP_PIN, 23),
        encode_jmp(JMP_PIN, 24),                    # second low ends a short packet
        encode_jmp(JMP_ALWAYS, 24),
        encode_jmp(isa.JMP_X_DEC, 20),              # 24
        encode_jmp(JMP_ALWAYS, 26),
        encode_jmp(JMP_PIN, 28),
        encode_jmp(JMP_ALWAYS, 30),
        encode_in(SRC_PINS, 1),                     # 28
        encode_jmp(JMP_PIN, 29),
        encode_irq(False, False, 4),                # 30 packet seen
        encode_jmp(JMP_ALWAYS, 5),                  # original token comparisons
    ]
    token.wrap_target, token.wrap = 30, 22

    # SM1 waits for the upper wire to rise at bit ten. Start looking
    # one bit earlier and allow six ticks for the edge. After each
    # payload sample, check the pair three clocks later. The original
    # watchdog still handles CRC failures. SM0 now raises PACKET.
    data[1:5] = [encode_jmp(JMP_PIN, 1), encode_jmp(JMP_PIN, 1), data[2], sync]
    data[6] = encode_set(isa.SET_X, 13, 1)
    data[10] = encode_wait(1, WAIT_PIN, 0)
    data[20:24] = [encode_in(SRC_PINS, 1, 1), encode_jmp(JMP_ALWAYS, 22),
                   encode_jmp(JMP_PIN, 20), encode_jmp(JMP_ALWAYS, 26, 1)]


class UsbDevice:
    TOKEN, DATA, IN, HS = 0, 1, 2, 3          # which machine runs which program
    HOLD, STALLED = 7, 6                      # IRQ flags: machine 0 raises HOLD and clears STALLED at every token for this device
    PACKET = 4                                # IRQ flag: a packet has ended
    MOST = 16                                 # words of received packets taken at one look, and kept waiting for their token

    def __init__(self, host, progs, dp, clk_hz=24e6, addr=0, full_speed=False, retry=False, interrupt_in=None,
                 registered_input=False):
        """Use the programs from usb_device.pio. dp is the D+ pad.

        Low speed at 24 MHz uses D− on dp+1. For full speed use a precise
        48 MHz clock, D− on dp−1, and the pull-up on D+. Both pads must be
        bidirectional. The lower pad is low in idle (J) at either speed.
        Both modes use eight-byte control packets and IRQ flag 3. Low
        speed uses IRQ flag 5 for SETUP. Full speed needs PIN_MATCH
        and the exact tick watchdog. The digital
        tests exercise clock error and jitter. Use a stable clock and suitable external
        line hardware. This is an endpoint zero experiment.

        registered_input=True reserves PIN_MATCH for the lower pad
        at both speeds. Ground the next pad above the pair. Its input
        inversion supplies a constant high to the data decoder. Use
        host.clear() before reusing the pads. See verif/usb_registered.

        retry=True listens for the host's ACK after a full-speed IN.
        If it is missing, sent() queues the same PID and bytes again.
        Keep calling sent() or Control.poll() even for the final packet.
        An early retry may get NAK until the next poll. This mode uses
        two more IRQ flags, 2 and 5, and SM3's watchdog and TX FIFO.

        Alternatively, interrupt_in=1 adds an independent eight-byte IN
        endpoint. Queue a report with device.interrupt.queue(data). See
        usb_reports.InterruptIn for resources and polling constraints.
        """
        _check(addr, 127, "USB address")
        self.interrupt = None
        if interrupt_in is not None:
            if not full_speed or retry or not isinstance(interrupt_in, int) or not 1 <= interrupt_in <= 15:
                raise ValueError("interrupt IN needs full speed, endpoint 1..15 and retry off")
        if retry and not full_speed:
            raise ValueError("ACK tracking needs full speed")
        original = progs
        self.registered_input = registered_input
        if registered_input and not full_speed and (clk_hz != 24000000 or not 0 <= dp < R.N_OE - 1):
            raise ValueError("registered low speed needs 24 MHz and consecutive bidirectional pads")
        self.retry, self._packet = retry, None
        if full_speed:
            if clk_hz != 48_000_000:
                raise ValueError("full speed needs a 48 MHz clock")
            if not 1 <= dp < R.N_OE:
                raise ValueError("D- and D+ need consecutive bidirectional pads")
            progs = _full_speed_programs(progs)
            if retry:
                _track_acks(progs, R.VPIN_MATCH if registered_input else dp - 1)
        else:
            progs = _low_speed_programs(progs)
        self.host, self.dp, self.addr, self.rx_addr = host, dp, None, None
        self.full_speed = full_speed
        self.dm = dp - 1 if full_speed else dp + 1
        self._pair = base = self.dm if full_speed else dp
        self._input = R.VPIN_MATCH if registered_input else base
        if registered_input:
            if base + 2 >= R.N_OE:
                raise ValueError("registered input needs a grounded pad above the pair")
            guard = 1 << (base + 2)
            if host.bus.read(R.INPUT_SYNC_BYPASS) & (7 << base):
                raise ValueError("registered input needs synchronized pads")
            invert = host.bus.read(R.PAD_IN_INV)
            if (host.bus.read(R.PINS) ^ invert) & guard:
                raise ValueError("ground the pad above the USB pair")
            host.bus.write(R.PAD_IN_INV, invert | guard)
            _registered_programs(original, progs, full_speed, retry)
            host.pin_match({base: 1})
        self._next_addr = None                                   # the address the queued packet's token word is for
        div = 1 if full_speed else int(round(clk_hz / 1.5e6 / 2))
        self._bit = 4 if full_speed else 2 * div
        if interrupt_in is not None:
            from .usb_reports import InterruptIn
            self.interrupt = InterruptIn(self, interrupt_in)
            progs["usb_hs"] = self.interrupt.program
        host.coder_config(nrzi=True, stuff=6, idle=0, pair=base)
        host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
        for sm, name in ((0, "usb_token"), (1, "usb_data"), (2, "usb_in"), (3, "usb_hs")):
            host.load_program(progs[name], sm)

        c = SMConfig.for_program(progs["usb_token"])
        rx_input = base + 1 if registered_input else base
        c.set_in_pins(rx_input).set_jmp_pin(R.VPIN_LINE).set_in_shift(True, False, 32)
        c.set_clkdiv_int_frac(div).set_edgesync(not full_speed).set_coder()
        host.sm_init(self.TOKEN, c)

        p = progs["usb_data"]
        c = SMConfig.for_program(p)
        c.set_in_pins(rx_input).set_jmp_pin(R.VPIN_LINE).set_sideset_pins(R.VPIN_CRC_LSB)
        c.set_in_shift(True, True, 32).set_mov_status(False, 1).set_tx_link()
        c.set_clkdiv_int_frac(div).set_edgesync(not full_speed).set_coder().set_crc()
        if full_speed:
            if not registered_input:
                host.pin_match({base: 1})
                c.set_jmp_pin(R.VPIN_MATCH)
            c.set_watchdog_ticks(p.public["watchdog"], 6 if registered_input else 3)
        else:
            c.set_watchdog(p.public["idle"], 4)
        host.sm_init(self.DATA, c, initial_pc=p.public["start"] if full_speed else 0)

        c = SMConfig.for_program(progs["usb_in"])
        c.set_in_pins(self._input).set_jmp_pin(R.VPIN_LINE).set_out_pins(base, 2).set_set_pins(base, 2)
        c.set_sideset_pins(R.VPIN_CRC_LSB)
        c.set_in_shift(True, False, 32).set_out_shift(True, True, 32).set_mov_status(False, 15)
        c.set_status_irq(self.HOLD)                              # "no packet ready" also while a new transfer has not been looked at
        c.set_clkdiv_int_frac(div).set_edgesync(not full_speed).set_coder().set_crc()
        if registered_input and not full_speed:
            c.set_edgesync(False).set_clkdiv_int_frac(4)
        self._in_cfg = c
        self._listening = progs["usb_in"].public["start"]         # from here on machine 2 is listening; below it, sending
        host.sm_init(self.IN, c, initial_pc=self._listening)

        if self.interrupt is None:
            self._handshakes(base, progs["usb_hs"])

        if not full_speed:
            host.bus.write(R.IRQ, (1 << _LS_SETUP) | (1 << _RX_READY))
        self.set_address(addr)
        host.set_enabled(0b1111)

    def _handshakes(self, base, program):
        host, retry = self.host, self.retry
        c = SMConfig.for_program(program)
        c.set_out_pins(base, 2).set_set_pins(base, 2).set_jmp_pin(R.VPIN_IRQ_LSB + 1)
        c.set_out_shift(True, False, 32).set_clkdiv_int_frac(self._bit // 4).set_coder()   # four ticks a bit
        c.set_mov_status(False, 0).set_status_irq(self.STALLED)  # its STATUS is that flag alone
        if retry:
            c.set_in_pins(self._input).set_in_shift(True, False, 32)
            c.set_status_irq(5).set_tx_peek().set_watchdog_ticks(0, 44)
        host.sm_init(self.HS, c)
        ack = SYNC | (PID["ACK"] << 8)
        nak_stall = SYNC | (PID["NAK"] << 8) | (SYNC << 16) | (PID["STALL"] << 24)
        if retry:
            self._load(self.HS, "y", (ack << 16) | 0xFFFF)
            host.put(self.HS, nak_stall)
            host.bus.write(R.IRQ, (1 << 2) | (1 << 5))
        else:
            self._load(self.HS, "isr", ack)
            self._load(self.HS, "y", nak_stall)
        host.sm_set_pins(self.HS, 2 << base, 3 << base)          # idle J on both latches

    def _exec(self, sm, instr):
        self.host.sm_exec(sm, instr)

    def _load(self, sm, reg, value):
        """A 32-bit constant into X, Y or the ISR, through the TX FIFO."""
        self.host.put(sm, value)
        self._exec(sm, isa.encode(isa.OP_PUSHPULL, 0xA0, 0))                         # pull
        self._exec(sm, isa.encode(isa.OP_MOV, ({"x": 1, "y": 2, "isr": 6}[reg] << 5) | 7, 0))   # mov x/y/isr, osr

    def set_address(self, addr):
        """The address the device answers to: 0 after a bus reset, then what
        SET_ADDRESS said. Both halves at once; a SET_ADDRESS is better
        served by the two calls below, one after the other."""
        self.set_rx_address(addr)
        self.set_tx_address(addr)

    def set_rx_address(self, addr, status=False):
        """The address at which machine 0 hears SETUP and OUT. It is stopped
        while its constants are replaced and starts again at its first
        instruction: it moves the two around at the end of every packet, and
        must not be caught halfway.

        After a SET_ADDRESS this can be done at once, before the status
        stage: the host sends nothing but IN to the old address from then
        on, and no SETUP to the new one until the status stage is over. So
        the first SETUP at the new address is heard however slow this side
        of SPI is. Pass status=True if this is a SET_ADDRESS and at
        least one more IN token on endpoint zero will arrive."""
        _check(addr, 127, "USB address")
        bit = 1 << self.TOKEN
        on = self.host._enable & bit
        self.host.set_enabled(bit, False)
        self._load(self.TOKEN, "y", token_word("SETUP", addr))
        self.host.put(self.TOKEN, token_word("OUT", addr))
        self._exec(self.TOKEN, isa.encode(isa.OP_PUSHPULL, 0xA0, 0))                 # pull: stays in the OSR
        self._exec(self.TOKEN, isa.encode(isa.OP_JMP, 0, 0))                         # jmp start
        self.host.set_enabled(on)
        if self.interrupt is not None:
            if status:
                self.interrupt._readdress(addr)
            else:
                self.interrupt._listen(addr)
        self.rx_addr = addr

    def set_tx_address(self, addr):
        """The address at which machine 2 answers IN, set from here: when
        the device is set up and after a bus reset. (After a SET_ADDRESS
        the chip changes it by itself: queue(), `then_addr`.) Nothing may be
        queued."""
        _check(addr, 127, "USB address")
        bit = 1 << self.IN
        on = self.host._enable & bit
        self.host.set_enabled(bit, False)
        self._load(self.IN, "y", token_word("IN", addr))
        self._exec(self.IN, isa.encode(isa.OP_OUT, (3 << 5) | 0, 0))                 # out null, 32: OSR empty again
        self._exec(self.IN, isa.encode_jmp(isa.JMP_ALWAYS, self._listening))         # jmp start
        self.host.set_enabled(on)
        self.addr, self._next_addr = addr, None

    def _osr_count(self):
        return (self.host.bus.read(R.sm_reg(self.IN, R.SM_DBG_STATE)) >> 8) & 0x3F

    def queue(self, name, payload=b"", then_addr=None):
        """Queue one data packet ("DATA0" or "DATA1", up to eight bytes) as
        the answer to the next IN. Until it is all in the FIFO the device
        answers NAK; the CRC is appended by the chip.

        then_addr: the address at which the device answers IN once this
        packet has gone out; None for the one it has. Only the empty packet
        that ends a SET_ADDRESS names another. The change is made by the
        chip, two ticks after the packet: a computer may use the new address
        2 ms after the request, and this side of SPI cannot promise to have
        seen the packet go by then. By default, losing this handshake
        requires a bus reset. With retry=True, sent() restores the old
        IN address on a missing ACK and queues the same status packet.
        An IN at the old address can go unanswered until that poll.

        The first word is the count and the first fifteen bits of sync and
        identifier; the sixteenth bit and the payload follow as a stream of
        bits, so there is always a second word. The last word is the IN
        token for machine 2 to listen for afterwards: sending uses up the
        register that held it.

        Nothing here makes the machine execute an instruction. A packet
        never ends on a word, and what is left of its last word has to go
        before the next. The driver used to drop it from here, and an
        instruction from the host that lands on one of the machine's ticks
        takes that tick: if the machine was in the middle of a token, it
        read the rest half a bit late, took the token for somebody else's
        and gave no answer. The program now drops the rest itself, as the
        last thing it does when it has sent."""
        if name not in ("DATA0", "DATA1"):
            raise ValueError("USB packet must be DATA0 or DATA1")
        if len(payload) > 8:
            raise ValueError("USB payload must contain at most eight bytes")
        if then_addr is not None:
            _check(then_addr, 127, "next USB address")
        for byte in payload:
            _check(byte, 255, "USB payload byte")
        if self.retry:
            payload = bytes(payload)
            self._packet = (name, payload, then_addr)
            self.host.bus.write(R.IRQ, 1 << 2)
        head = SYNC | (PID[name] << 8)                           # sixteen bits, the first to go out lowest
        stream = (head >> 15) | (int.from_bytes(payload, "little") << 1)
        nbits = 1 + 8 * len(payload)
        words = [(stream >> k) & 0xFFFFFFFF for k in range(0, nbits, 32)]
        # The machine takes "as many words wait as STATUS_N says" for "a
        # whole packet is there". While the words are being written that
        # number is one no FIFO can hold; when they are all in, it becomes
        # the number of words that follow the first (the first has left
        # the FIFO for the OSR by then). Setting the true number before the
        # words, as this did until December 8, has a hole: the first word
        # is in the FIFO for up to a tick before the machine takes it, and
        # if the machine decides about an IN in that tick, a packet of two
        # words looks whole with one.
        execctrl = R.sm_reg(self.IN, R.SM_EXECCTRL)
        self._in_cfg.set_mov_status(False, 15)
        self.host.bus.write(execctrl, self._in_cfg.execctrl)
        count = 8 * len(payload) - 2 if payload else 0
        self._next_addr = self.addr if then_addr is None else then_addr
        words.append(token_word("IN", self._next_addr))
        self.host.put(self.IN, count | ((head & 0x7FFF) << 17))
        self.host.bus.idle(self._bit)        # the FIFO holds four: the first has to be in the OSR before the fifth comes
        for w in words:                      # (over SPI that takes no waiting: a write is longer than a tick)
            self.host.put(self.IN, w)
        self._in_cfg.set_mov_status(False, len(words))
        self.host.bus.write(execctrl, self._in_cfg.execctrl)

    def sent(self):
        """True when the queued packet has gone out (and with retry=True,
        was acknowledged), or none was queued:
        nothing in the FIFO and the machine back at listening. (Every packet
        has a second word, and the last word of a packet, the token, leaves
        the FIFO only when the machine has sent the packet.) From then on
        `addr` is the address that packet's token word named."""
        gone = (self.host.tx_empty(self.IN)
                and self.host.bus.read(R.sm_reg(self.IN, R.SM_ADDR)) >= self._listening)
        if self.interrupt is not None:
            self.interrupt._finish_address()
        if gone and self._packet is not None:
            # The listener waits at most 44 clocks and takes 17 samples
            # at four clocks each. On SPI the reads alone take longer.
            self.host.bus.idle(128)
            flags = self.host.bus.read(R.IRQ)
            if not (flags & (1 << 2)):
                if not (flags & (1 << self.HOLD)):
                    if self._next_addr != self.addr:
                        self.set_tx_address(self.addr)
                    self.queue(*self._packet)
                return False
            self._packet = None
        if gone and self._next_addr is not None:
            self.addr, self._next_addr = self._next_addr, None
        return gone

    def cancel(self):
        """Drop a packet that was queued and has not gone out: a new SETUP
        or a bus reset ends the transfer it belonged to. While the HOLD flag
        is up machine 2 cannot start sending, so it is left running (it may
        be listening to a token at this moment). Otherwise it is stopped for
        the moment; False if the packet is going out just then (it is cut up
        and no host will take it): call again."""
        self._packet = None
        if self.sent():
            return True
        held = self.host.bus.read(R.IRQ) >> self.HOLD & 1
        bit = 1 << self.IN
        on = self.host._enable & bit
        if not held:
            self.host.set_enabled(bit, False)
        listening = held or self.host.bus.read(R.sm_reg(self.IN, R.SM_ADDR)) >= self._listening
        if listening:
            self._next_addr = None                               # its token word goes with it: the address stays
            self.host.sm_clear_fifos(self.IN, self._in_cfg.shiftctrl)
            if self._osr_count() < 32:
                # The packet's first word is already in the OSR (an empty OSR takes a word as soon as there
                # is one). Only an instruction from here can drop it, and such an instruction can cost the
                # machine a tick in the middle of a token (see queue()): one IN in some hundreds of the
                # transfers a host abandons then gets no answer, and the host asks again.
                self._exec(self.IN, isa.encode(isa.OP_OUT, (3 << 5) | 0, 0))        # out null, 32
        if not held:
            self.host.set_enabled(on)
        return listening

    def stall(self):
        """Answer STALL instead of NAK until the next SETUP (machine 0
        lowers the flag): for a request this device does not know."""
        self.host.bus.write(R.IRQ_FORCE, 1 << self.STALLED)

    def reset_seen(self):
        """True while the host holds both lines low: a bus reset.

        One look at the pins is not enough. Both lines are also low for two
        bit times at the end of every packet, and once a millisecond in
        between (the host's keep-alive). Two looks are not enough either:
        each can land on one of those. A host that keeps asking and a
        device that keeps saying NAK put two ends of packet about 24 bit
        times apart, and reads over SPI can be exactly that far apart.

        So: lower the flag that machine 1 raises whenever a packet has
        ended; look; let more time pass than any end of packet lasts (USB
        allows 2.5 us for this, so wait 30 full-speed or five low-speed
        bit times); look again; read the flag. Both lines low at both looks and
        no packet ended in between: that was one stretch of low, and only a
        reset is that long.

        On a real board the wait is the SPI transactions themselves. The
        two looks must be less than a millisecond apart, or each could land
        on a keep-alive: keep SCK at 100 kHz or more."""
        bus, pair = self.host.bus, 3 << self._pair
        if bus.read(R.PINS) & pair:
            return False                                # nearly always: one read
        bus.write(R.IRQ, 1 << self.PACKET)
        if bus.read(R.PINS) & pair:
            return False
        bus.idle((30 if self.full_speed else 5) * self._bit)
        # After a genuine packet end a split in the following packet
        # can line up with the final read. Reject an isolated low.
        if self.registered_input and bus.read(R.PINS) & pair:
            return False
        return not bus.read(R.PINS) & pair and not (bus.read(R.IRQ) >> self.PACKET) & 1

    def request(self):
        """What arrived for this device since the last call: None, or
        ("SETUP", eight bytes) or ("OUT", b"") (the status stage of a
        request). Machine 1 passes on a packet's payload, then, if its CRC
        was right, the token it came after: two words and the token for a
        SETUP, the token alone for an OUT with an empty packet. Words of
        packets whose CRC was wrong are dropped. Flag 3 marks a completed
        transfer. Low speed can keep a SETUP and its empty status OUT
        together. If a new SETUP overtakes an earlier request, only
        the latest transfer is delivered.

        A token for this device ends whatever transfer came before it:
        machine 0 raises the HOLD flag when it sees one, and machine 2
        answers NAK while that is up, so a packet queued for the old
        transfer cannot go out. Here, with the request in hand, that packet
        is dropped and the flag lowered; what is queued from now on belongs
        to this request."""
        # At most MOST words a look, and no more than that kept: a D+ wire
        # with nothing on it (the plug not in) picks up the SPI wires
        # beside it, and the receiver then hands on a word for every one
        # read here. On a Pico that loop ended in a MemoryError (the board
        # page, December 13).
        interrupt = getattr(self, "interrupt", None)
        words = []
        while len(words) < self.MOST and not self.host.rx_empty(self.DATA):
            words.append(self.host.get(self.DATA))
            if interrupt is not None:
                # Even the fastest reader must give SM3 time for the
                # store lookup that sends the ACK for this very request.
                self.host.bus.idle(2)
        self._pending = (getattr(self, "_pending", []) + words)[-self.MOST:]
        # Even a bad packet can put an exact copy of a token in the
        # FIFO. SM0 clears READY before data. SM1 sets it after the
        # final PUSH, only when the CRC passed. Check for more words
        # AFTER reading READY. The token can arrive between SPI reads.
        if not self._pending or len(words) == self.MOST:
            return None
        flags = self.host.bus.read(R.IRQ)
        if not flags & (1 << _RX_READY) or not self.host.rx_empty(self.DATA):
            return None
        i = len(self._pending) - 1
        clear = 1 << self.HOLD
        if not self.full_speed and flags & (1 << _LS_SETUP):
            clear |= 1 << _LS_SETUP
            # A complete pair just fits in the FIFO. With no SETUP
            # flag the preceding word could be an unchecked payload.
            if (i == 3 and self._pending[i] == token_word("OUT", self.rx_addr)
                    and self._pending[i - 1] == token_word("SETUP", self.rx_addr)):
                i -= 1
        for kind, n in (("SETUP", 2), ("OUT", 0)):
            if i < n or self._pending[i] != token_word(kind, self.rx_addr):
                continue
            data, self._pending = self._pending[i - n:i], self._pending[i + 1:]
            raw = b"".join(bytes((w >> s) & 0xFF for s in (0, 8, 16, 24)) for w in data)
            self.cancel()
            self.host.bus.write(R.IRQ, clear)
            return kind, raw
        return None


class Control:
    """Endpoint 0 for the standard requests of an enumeration, from the far
    side of SPI. `poll()` now and then (not more often than every three bit
    times): it reads what arrived and queues the next packet of the answer
    when the last one has gone. (The address after a SET_ADDRESS is changed
    by the chip: UsbDevice.queue().)
    descriptors: {(type, index): bytes}, as GET_DESCRIPTOR names them.
    For a descriptor requested from an interface (0x81), use a third
    key element giving the interface number.

    vendor: called for every request that is not a standard one (a vendor
    or class request: bits 5 and 6 of its first byte), as
    vendor(kind, request, value, index, length). It returns the bytes of the
    data stage for a request that reads, b"" for one that only tells the
    device something, or None for a request it does not know. A request
    that brings data of its own (kind without bit 7, length above 0) is not
    passed on: this driver has no data stage towards the device.

    A request it does not know is answered with STALL. For full-speed IN
    retransmission, construct the underlying UsbDevice with retry=True."""
    GET_STATUS, SET_ADDRESS, GET_DESCRIPTOR, GET_CONFIGURATION, SET_CONFIGURATION = 0, 5, 6, 8, 9

    def __init__(self, dev, descriptors, packet=8, vendor=None):
        self.dev, self.descriptors, self.packet, self.vendor = dev, descriptors, packet, vendor
        self.configuration = 0
        self._tx = []

    def _answer(self, data, length):
        """The packets of a data stage: DATA1 first, alternating, with an
        empty one at the end if the host asked for more than there is and
        the last packet is full."""
        data = bytes(data[:length])
        parts = [data[i:i + self.packet] for i in range(0, len(data), self.packet)]
        if not parts or (len(data) < length and len(parts[-1]) == self.packet):
            parts.append(b"")
        return [("DATA0" if i % 2 else "DATA1", part) for i, part in enumerate(parts)]

    def poll(self):
        """One step. Returns what happened, for the caller's interest:
        ("RESET",), ("SETUP", eight bytes), ("OUT", b"") or None."""
        dev = self.dev
        if dev.reset_seen():
            self._tx = []
            dev.cancel()
            if dev.addr or dev.rx_addr or self.configuration:
                self.configuration = 0
                dev.set_address(0)
            return ("RESET",)
        r = dev.request()
        if r is not None and r[0] == "SETUP":
            kind, request, value, index, length = struct.unpack("<BBHHH", r[1])
            self._tx = []
            answer = None
            if kind & 0x60 and self.vendor is not None and (kind & 0x80 or not length):
                answer = self.vendor(kind, request, value, index, length)
            if kind & 0x60:
                if answer is None:
                    dev.stall()
                elif kind & 0x80:
                    self._tx = self._answer(answer, length)
                else:
                    self._tx = [("DATA1", b"")]
            elif (kind, request) == (0x80, self.GET_DESCRIPTOR) and (value >> 8, value & 0xFF) in self.descriptors:
                self._tx = self._answer(self.descriptors[value >> 8, value & 0xFF], length)
            elif ((kind, request) == (0x81, self.GET_DESCRIPTOR)
                  and (value >> 8, value & 0xFF, index) in self.descriptors):
                self._tx = self._answer(self.descriptors[value >> 8, value & 0xFF, index], length)
            elif (kind, request) == (0x80, self.GET_STATUS):
                self._tx = self._answer(b"\0\0", length)
            elif (kind, request) == (0x80, self.GET_CONFIGURATION):
                self._tx = self._answer(bytes([self.configuration]), length)
            elif (kind, request) == (0x00, self.SET_ADDRESS):
                dev.set_rx_address(value & 0x7F, status=True)  # SETUP and OUT: now; IN: the chip, when the status stage is over
                self._tx = [("DATA1", b"", value & 0x7F)]
            elif (kind, request) == (0x00, self.SET_CONFIGURATION):
                self._tx = [("DATA1", b"")]
                self.configuration = value & 0xFF
            else:
                dev.stall()
        if r is not None and r[0] == "OUT":
            # the status stage of a read: the host has all it wants, whatever was still to come
            self._tx = []
        if dev.sent() and self._tx:
            dev.queue(*self._tx.pop(0))
        return r
