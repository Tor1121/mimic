"""Pico W. Reset the FPGA before loading a vector."""
import pico_fpga


def reference():
    import rp2
    from machine import Pin
    from programs import uart_tx

    @rp2.asm_pio(out_init=rp2.PIO.OUT_HIGH, sideset_init=rp2.PIO.OUT_HIGH,
                 out_shiftdir=rp2.PIO.SHIFT_RIGHT)
    def tx():
        pull().side(1)[7]
        set(x, 7).side(0)[7]
        label("bitloop")
        out(pins, 1)
        jmp(x_dec, "bitloop")[6]

    if list(tx[0]) != uart_tx.instructions:
        raise ValueError("uart_tx differs")
    pin = Pin(2)
    sm = rp2.StateMachine(0, tx, freq=4000000, out_base=pin, sideset_base=pin)
    sm.active(1)
    return sm


def load(name):
    host = pico_fpga.connect(clk_hz=40000000)
    with open('jan_vectors/' + name + '.txt') as source:
        rows = [tuple(map(int, line.split())) for line in source]
    for addr, value in rows[:-1]:
        host.bus.write(addr, value)
    sm = reference() if name == 'dual' else None

    def go():
        host.bus.write(*rows[-1])
        if sm:
            sm.put(0x55)
    return go
