"""Exercise the optional demo directly on the same two Verilated TT tops."""
import ctypes
import sys

from test_bench_session import Session, strokes, ADDRESS
import net_keyboard
from mimic.host import Host
from mimic.spi import SpiBus


def run(lib):
    chip = ctypes.CDLL(lib)
    chip.clocks(20, -1, 8, None)
    chip.clocks(20, 1, 8, None)
    s = Session(strokes("Hi 1"), first=(1,), second=(2,), lose_ack=(6,), interval=130000)
    s.model = s
    s.pads_oe = s.pads_out = 0
    pc = s.laptop
    pc.attach(s)

    def advance(n, spi=1):
        for _ in range(n):
            if pc.n > 4000000:
                raise TimeoutError(s.phase)
            usb = pc.pads() & 12
            state = chip.keyboard_clock(spi, usb | (pc.mid() & 64), usb | pc.end())
            s.pads_out, s.pads_oe = state & 255, (state >> 8) & 255
        return state

    def xfer(tx):
        rx = bytearray()
        advance(4, 0)
        for byte in tx:
            value = 0
            for bit in reversed(range(8)):
                mosi = ((byte >> bit) & 1) << 2
                value = value * 2 + ((advance(4, mosi) >> 19) & 1)
                advance(4, mosi | 2)
            rx.append(value)
        advance(4, 0)
        advance(8)
        return rx

    def log(line):
        print(line)
        s.log(line)

    def switch(tx):
        if s.switched is None:
            s.switched = pc.n, s.asked
        return xfer(tx)

    # Scale setup quiet time and polling together, as in the model bench.
    net_keyboard.QUIET = 40
    host = Host(SpiBus(xfer))
    _, address = net_keyboard.run(host, log, clock=lambda: pc.n * 32 // s.interval,
                                  xfer=switch)
    assert address == ADDRESS
    s.switched = pc.n - s.switched[0], s.asked - s.switched[1]
    assert s.switched[1] == 0 and s.switched[0] * 32 < 28 * s.interval
    s.phase = "alone"
    while s.phase != "stop it":
        advance(200)
    assert s.check() == "Hi 1"
    chip.clocks(20, -1, 8, None)
    chip.clocks(20, 1, 8, None)
    s.phase = "stopped"
    while s.phase != "done":
        advance(200)
    print("PASS keyboard and reset")


if __name__ == '__main__':
    run(sys.argv[1])
