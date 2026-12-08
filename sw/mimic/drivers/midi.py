"""MIDI: host drivers for the UART programs at MIDI's speed.

MIDI is a UART at 31,250 bits a second, so the chip needs no program of its
own for it: `uart_tx` sends and `uart_rx` receives (sw/examples). What MIDI
adds is the meaning of the bytes, and that is the host's business:

    out = MidiOut(host, sm, uart_tx, pin, clk_hz)
    out.note_on(60, 100)                  # middle C on channel 1
    out.note_off(60)

    inp = MidiIn(host, sm, uart_rx, pin, clk_hz)
    for message in inp.poll():            # (status byte, data bytes...) each
        ...
"""
from ..host import SMConfig

BAUD = 31250
# data bytes that follow each kind of status byte (its top four bits)
DATA_BYTES = {0x8: 2, 0x9: 2, 0xA: 2, 0xB: 2, 0xC: 1, 0xD: 1, 0xE: 2}


class MidiOut:
    def __init__(self, host, sm, prog, pin, clk_hz):
        """prog: `uart_tx`. pin: the pad that drives the MIDI line."""
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 1).set_sideset_pins(pin).set_out_shift(True, False, 32)
        c.set_clkdiv(clk_hz / (8 * BAUD))                 # eight ticks a bit
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)          # the line rests high
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, data):
        """Bytes as they are."""
        for byte in bytes(data):
            self.host.put_blocking(self.sm, byte)

    def note_on(self, note, velocity=64, channel=1):
        self.send([0x90 | (channel - 1) & 15, note & 127, velocity & 127])

    def note_off(self, note, velocity=0, channel=1):
        self.send([0x80 | (channel - 1) & 15, note & 127, velocity & 127])

    def control(self, controller, value, channel=1):
        self.send([0xB0 | (channel - 1) & 15, controller & 127, value & 127])

    def program(self, number, channel=1):
        self.send([0xC0 | (channel - 1) & 15, number & 127])


class MidiIn:
    def __init__(self, host, sm, prog, pin, clk_hz):
        """prog: `uart_rx`. pin: the pad the MIDI line arrives on."""
        self.host, self.sm = host, sm
        self._status, self._data = None, []
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(True, False, 32)
        c.set_clkdiv(clk_hz / (8 * BAUD))
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    def read(self):
        """The bytes that have arrived since the last call."""
        out = bytearray()
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm) >> 24)
        return bytes(out)

    def poll(self):
        """The channel messages completed since the last call, each a tuple
        (status, data...). A sender may leave out a status byte that repeats
        the one before ("running status"); it is put back here. System
        messages (status 0xF0 and above) are passed over."""
        out = []
        for byte in self.read():
            if byte >= 0xF8:
                continue                                  # a real-time byte may come anywhere, even inside a message
            if byte & 0x80:
                self._status, self._data = (byte if byte < 0xF0 else None), []
                continue
            if self._status is None:
                continue
            self._data.append(byte)
            if len(self._data) == DATA_BYTES[self._status >> 4]:
                out.append((self._status,) + tuple(self._data))
                self._data = []
        return out
