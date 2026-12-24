"""DHT11, DS18B20, a rotary encoder and an HX711 with its load cell
(docs/parts-tests.md)."""
from mimic import isa, regs as R
from mimic.drivers.dht11 import Dht11
from mimic.drivers.hx711 import Hx711

import parts_lib as lib
import parts_programs

DQ = 0                                              # DS18B20, the pad parts_demo.py uses
DHT = 1
ENCODER = 13                                        # DT; CLK is on the next input
HX_CLOCK, HX_DATA = 6, 15


# ---- DHT11 ------------------------------------------------------------------

def dht11(host, log, clk_hz, reads=5, pause_ms=2200):
    """The sensor's own checksum is the judge. Its first answer is an old
    measurement, so it is read and not counted."""
    dev = Dht11(host, 0, parts_programs.dht11, DHT, clk_hz)
    lib.sleep_ms(1200)
    good, degrees = 0, []
    for k in range(reads + 1):
        try:
            humidity, temperature = dev.read()
            fine = 5 <= humidity <= 95 and 5 <= temperature <= 45
            text = "%.1f %% humidity, %.1f C, checksum right%s" % (
                humidity, temperature, "" if fine else ", but no room is like that")
        except (TimeoutError, ValueError) as error:
            fine, text = False, str(error)
        if k == 0:
            log("DHT11, not counted: %s" % text)
        else:
            log("DHT11 reading %d: %s: %s" % (k, text, lib.verdict(fine)))
            if fine:
                good += 1
                degrees.append(temperature)
        if k < reads:
            lib.sleep_ms(pause_ms)
    steady = good == reads and max(degrees) - min(degrees) <= 2
    log("DHT11: %d of %d readings right%s" % (good, reads, "" if steady or good < reads else ", but they jump"))
    return steady


# ---- DS18B20 ------------------------------------------------------------------

def pico_temperature(rom):
    """The Pico's own 1-Wire code reads the same sensor over GP4."""
    from ds18x20 import DS18X20
    from machine import Pin
    from onewire import OneWire
    return DS18X20(OneWire(Pin(4))).read_temp(bytearray(rom))


class OneWireBus:
    """Mimic as 1-Wire controller, with Raspberry Pi's onewire program."""

    def __init__(self, host, sm, prog, pin, clk_hz):
        self.host, self.sm = host, sm
        self.reset_at = prog.public["reset_bus"]
        lib.machine(host, sm, prog, pc=prog.public["fetch_bit"], enable=False, in_shift=(True, True, 8),
                    out_shift=(True, True, 8), in_pins=(pin,), sideset_pins=(pin,), clkdiv=(clk_hz / 1000000,))
        host.sm_set_pins(sm, 0, 1 << pin)           # the pad only ever pulls low
        host.sm_set_pindirs(sm, 0, 1 << pin)
        host.set_enabled(1 << sm)

    def reset(self):
        """True if a device answered with its presence pulse."""
        self.host.sm_exec(self.sm, isa.encode_jmp(isa.JMP_ALWAYS, self.reset_at))
        return not self.host.get_blocking(self.sm) & 1

    def write(self, data):
        for byte in data:
            self.host.put_blocking(self.sm, byte)
            self.host.get_blocking(self.sm)         # every slot also brings a bit

    def read(self, count):
        got = bytearray()
        for _ in range(count):
            self.host.put_blocking(self.sm, 0xFF)
            got.append(self.host.get_blocking(self.sm) >> 24)
        return bytes(got)


def ds18b20(host, log, clk_hz, second=pico_temperature, search=None, convert_ms=800):
    """Mimic reads the sensor and checks both of its CRCs, the Pico reads the
    same sensor with other people's code, and then parts_demo.py lets the
    Pico search the wire while Mimic plays a second device on it."""
    import pico_examples
    from mimic.drivers.onewire_device import crc8

    bus = OneWireBus(host, 0, pico_examples.onewire, DQ, clk_hz)
    if not bus.reset():
        log("DS18B20: nobody answers the reset")
        return False
    bus.write(b"\x33")                              # read ROM: right only with one device on the wire
    rom = bus.read(8)
    ok = rom[0] == 0x28 and crc8(rom) == 0
    log("DS18B20 serial number %s: %s" % (lib.hexs(rom), lib.verdict(ok)))
    if not ok:
        return False
    bus.reset()
    bus.write(b"\xcc\x44")                          # measure
    lib.sleep_ms(convert_ms)
    bus.reset()
    bus.write(b"\xcc\xbe")
    pad = bus.read(9)
    raw = pad[0] | pad[1] << 8
    degrees = (raw - 65536 if raw & 0x8000 else raw) / 16
    ok = crc8(pad) == 0 and any(pad) and 5 <= degrees <= 45
    log("DS18B20 scratchpad %s, %.2f C: %s" % (lib.hexs(pad), degrees, lib.verdict(ok)))
    host.clear()                                    # Mimic lets go of the wire
    if second is not None:
        other = second(rom)
        same = other is not None and abs(other - degrees) < 0.01       # one stored result, read twice
        log("the Pico reads %s C from the same sensor: %s" % (other, lib.verdict(same)))
        ok = ok and same
    if search is None:
        import parts_demo

        def search():
            return parts_demo.search(host, log, parts_demo.pico_wire(), clk_hz)
    return search() and ok


# ---- rotary encoder --------------------------------------------------------------

class Encoder:
    """Raspberry Pi's quadrature_encoder. It has to
    start at address 0 and leaves little room behind it. On this chip that
    is one machine's own memory, and the others keep theirs."""

    def __init__(self, host, sm, clk_hz, first=ENCODER, steps_per_s=20000):
        import pico_examples
        self.host, self.sm = host, sm
        lib.machine(host, sm, pico_examples.quadrature_encoder, in_pins=(first,), jmp_pin=(first,),
                    in_shift=(False, False, 32), clkdiv=(max(1, clk_hz / (10 * steps_per_s)),))

    def count(self):
        """Empty the queue of old counts and take a fresh one."""
        for _ in range(self.host.rx_level(self.sm) + 1):
            value = self.host.get_blocking(self.sm)
        return value - (1 << 32) if value >> 31 else value


def encoder(host, log, clk_hz, turn=80, seconds=60):
    dial = Encoder(host, 0, clk_hz)
    lib.sleep_ms(5)
    start = shown = dial.count()
    log("Mark the knob's position. Turn it one full turn clockwise, then back to the mark. %d s." % seconds)
    high = low = at = 0
    still = lib.Until(1500)
    late = lib.Until(seconds * 1000)
    while not late.over():
        now = dial.count() - start
        if now != at:
            at, still = now, lib.Until(1500)
            high, low = max(high, at), min(low, at)
        if abs(at - shown) >= 8:
            shown = at
            log("count %d" % at)
        if max(high, -low) >= turn // 2 and abs(at) <= 4 and still.over():
            break                                   # it has been away, and is back and at rest
        lib.sleep_ms(5)
    ok = abs(high - turn) <= 8 and low >= -8 and abs(at) <= 4
    log("encoder: highest %d, lowest %d, last %d; expected %d, 0 and 0 (within 8, 8 and 4): %s"
        % (high, low, at, turn, lib.verdict(ok)))
    if -low > high:
        log("It counts the other way round: exchange the wires of CLK and DT, or turn the other way.")
    return ok


# ---- HX711 and load cell --------------------------------------------------------

def hx711(host, log, clk_hz, grams=None, step_s=30, least=2000):
    """Two equal weights, one after the other. Whatever the scale factor is,
    the second must add what the first did, and taking them off must bring
    back zero. `least`: the smallest step in counts that is worth judging."""
    dev = Hx711(host, 0, parts_programs.hx711, HX_DATA, HX_CLOCK, clk_hz)
    for _ in range(4):
        dev.read()                                  # the converter settles for four conversions
    empty = [dev.read() for _ in range(10)]
    zero, noise = sum(empty) // len(empty), max(empty) - min(empty)
    alive = noise > 0 and all(abs(v) < 0x7FFFFF for v in empty)
    log("HX711 empty: %d, the ten readings lie within %d counts: %s" % (zero, noise, lib.verdict(alive)))
    if not alive:
        log("Ten equal readings or a full scale one: check the four wires of the load cell.")
        return False
    enough = max(least, 20 * noise)

    def settled(what, moved):
        """Ask for something, then wait for a new and steady value."""
        log("%s %d s." % (what, step_s))
        late, last = lib.Until(step_s * 1000), []
        while not late.over():
            last = (last + [dev.read()])[-5:]
            if len(last) == 5 and max(last) - min(last) <= max(3 * noise, enough // 20):
                value = sum(last) // 5 - zero
                if moved(value):
                    log("HX711: %d counts" % value)
                    return value
        log("HX711: no steady change in time, last readings %s" % [v - zero for v in last])
        return None

    one = settled("Put the first weight on.", lambda v: abs(v) > enough)
    if one is None:
        return False
    two = settled("Put the second, equal weight on top.", lambda v: abs(v - one) > abs(one) // 4)
    if two is None:
        return False
    back = settled("Take both off.", lambda v: abs(v) < abs(one) // 4)
    if back is None:
        return False
    ok = abs(two - 2 * one) * 20 <= abs(2 * one) and abs(back) * 20 <= abs(one)
    log("HX711: second step / first step = %.3f (0.9 to 1.1), left over %.1f %% of a step (up to 5): %s"
        % ((two - one) / one, 100 * abs(back) / abs(one), lib.verdict(ok)))
    if grams and ok:
        log("HX711: %.1f counts a gram" % (two / (2 * grams)))
    return ok
