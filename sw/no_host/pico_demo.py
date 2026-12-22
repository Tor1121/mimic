"""Use from a fresh reset. The two roles share a Pico but no wires."""
from array import array
import demo


def capture(host, code, port, full=False):
    listener = demo.listen(host, code)
    for pointer, count in ([(0, 256)] if full else [(16, 3), (19, 2)]):
        port.writeto(0x50, bytes([pointer]), False)
        print("Original", pointer, port.readfrom(0x50, count))
    return listener.read()


def probe(port):
    def read(pointer, count):
        port.writeto(0x50, bytes([pointer]), False)
        print("Read", pointer, port.readfrom(0x50, count))

    read(17, 5)
    if port.writeto(0x50, b"\x12\x31\xa2") != 3:
        raise RuntimeError("short write")
    read(16, 5)
    for write in (True, False):
        try:
            if write:
                port.writeto(0x58, b"\x10")
            else:
                port.readfrom(0x58, 1)
        except OSError:
            print("Check NACK at 58", "W" if write else "R")
        else:
            raise RuntimeError("unexpected ACK at 58")
    read(18, 2)


PEER = b"\x02\x00\x01\x02\x03\x04"
SOURCE = bytes([169, 254, 77, 1])


def samples(body, bad=False):
    """Pico PIO shifts right, one half-bit per tick, ending low."""
    raw = b"\x55" * 7 + b"\xd5" + body + (bytes(4) if bad else demo.ethernet_fcs(body))
    words = array("I")
    word = 0
    for i, byte in enumerate(raw):
        for j in range(8):
            word |= (2 if byte >> j & 1 else 1) << (2 * j + 16 * (i % 2))
        if i % 2:
            words.append(word)
            word = 0
    words.append(63)  # six high ticks then quiet
    return words


def packets():
    from eth_ping import MAC, IP
    arp, ping = demo.requests(MAC, IP, PEER, SOURCE)
    return (samples(arp[:41] + b"\x4e" + arp[42:]), samples(arp, True),
            samples(arp), samples(ping), samples(arp), samples(ping))


def send():
    """Digital 10BASE-T peer on GP8. Reserve PIO0 SM0 and its TX DREQ."""
    from machine import Pin
    import rp2
    import time

    @rp2.asm_pio(out_init=rp2.PIO.OUT_LOW, out_shiftdir=rp2.PIO.SHIFT_RIGHT,
                 autopull=True, pull_thresh=32)
    def line():
        out(pins, 1)

    sm = rp2.StateMachine(0, line, freq=20000000, out_base=Pin(8))
    dma = rp2.DMA()
    ctrl = dma.pack_ctrl(size=2, inc_read=True, inc_write=False, treq_sel=0)
    sm.active(1)
    try:
        for data in packets():
            dma.config(read=data, write=sm, count=len(data), ctrl=ctrl, trigger=True)
            while dma.active():
                pass
            time.sleep_ms(1)
    finally:
        sm.active(0)
        dma.close()
