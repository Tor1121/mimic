"""An infrared LED, a 38 kHz receiver module and an NEC remote control
(docs/parts-tests.md). The three programs are Raspberry Pi's."""
from mimic import regs as R

import parts_lib as lib
import pico_examples

LED, RECEIVER = 9, 12
TICK = 0.0005625                                    # a burst: 21 periods of the carrier


def receiver(host, sm, clk_hz):
    lib.machine(host, sm, pico_examples.nec_receive, in_shift=(True, True, 32), fifo_join=("rx",),
                in_pins=(RECEIVER,), jmp_pin=(RECEIVER,), clkdiv=(clk_hz * TICK / 10,))


def frame(address, command):
    """Address, its opposite, command, its opposite, lowest byte first."""
    return address | (address ^ 255) << 8 | command << 16 | (command ^ 255) << 24


def infrared(host, log, clk_hz, frames=((0x00, 0xFF), (0x55, 0xAD), (0xA5, 0x3C), (0xFF, 0x01), (0x12, 0x80))):
    """Mimic sends through the LED and the air, the receiver module takes the
    carrier off, and Mimic reads what it says. Then it listens to silence:
    whatever is in the room must not look like a frame."""
    lib.drive(host, 0, {LED: 0})
    lib.machine(host, 0, pico_examples.nec_carrier_burst, enable=False, set_pins=(LED, 1),
                clkdiv=(clk_hz / (4 * 38222),))
    lib.machine(host, 1, pico_examples.nec_carrier_control, enable=False, out_shift=(True, False, 32),
                fifo_join=("tx",), clkdiv=(clk_hz * TICK / 2,))
    host.bus.write(R.IRQ, 0xFF)
    receiver(host, 2, clk_hz)
    host.set_enabled(3)
    ok = True
    for address, command in frames:
        sent = frame(address, command)
        host.put(1, sent)
        lib.sleep_ms(90)                            # the longest frame lasts 68 ms
        got = []
        while not host.rx_empty(2):
            got.append(host.get(2))
        good = got == [sent]
        log("infrared: sent %08x, the receiver gave %s: %s"
            % (sent, " ".join("%08x" % w for w in got) or "nothing", lib.verdict(good)))
        ok = ok and good
        lib.sleep_ms(30)
    lib.sleep_ms(200)
    quiet = host.rx_empty(2)
    log("infrared: silence reads as silence: %s" % lib.verdict(quiet))
    return ok and quiet


def remote(host, log, clk_hz, keys=5, seconds=40):
    """Somebody else's remote control. A frame counts if its last byte is
    the opposite of the one before, which chance gives one time in 256."""
    receiver(host, 0, clk_hz)
    log("Press %d different keys, one after another, a second apart. %d s." % (keys, seconds))
    seen, damaged = [], 0
    late = lib.Until(seconds * 1000)
    while len(seen) < keys and not late.over():
        if host.rx_empty(0):
            lib.sleep_ms(10)
            continue
        word = host.get(0)
        address, command = word & 0xFFFF, (word >> 16) & 255
        if (word >> 24) ^ command != 255:
            damaged += 1
            log("remote: %08x is damaged, or no NEC frame" % word)
        elif command not in seen:
            seen.append(command)
            log("remote: address %04x, key %02x" % (address, command))
    ok = len(seen) == keys and damaged <= 1
    log("remote: %d different keys with a right check byte, %d damaged frames (at most 1): %s"
        % (len(seen), damaged, lib.verdict(ok)))
    return ok
