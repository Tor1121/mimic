"""Pico W REPL helper. Use a freshly reset chip for each vector."""
import pico_fpga


def load(name):
    host = pico_fpga.connect(clk_hz=40000000)
    with open('jan_vectors/' + name + '.txt') as source:
        rows = [tuple(map(int, line.split())) for line in source]
    for addr, value in rows[:-1]:
        host.bus.write(addr, value)
    return lambda: host.bus.write(*rows[-1])
