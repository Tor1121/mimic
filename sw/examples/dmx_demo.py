#!/usr/bin/env python3
"""DMX512 on Mimic, on a PC: the worked example of docs/tutorial.md.

    cd sw && python3 examples/dmx_demo.py [out.vcd]

Assembles dmx_tx.pio, runs it on the reference model behind the SPI port
(what the chip's pins would see with a 50 MHz clock), decodes the line as a
DMX512 receiver would and writes the waveform to a VCD file.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mimic.asm import assemble_one
from mimic.drivers.dmx import DmxTx
from mimic.peers import decode_dmx
from mimic.sim import Sim

PIN = 13                                       # uo_out[5] on the Tiny Tapeout board

prog = assemble_one((pathlib.Path(__file__).parent / "dmx_tx.pio").read_text())
print(prog.listing())

sim = Sim(spi=True)                            # host -> SPI -> model, as on the chip
dmx = DmxTx(sim.host, 0, prog, PIN, clk_hz=50e6)
begin = len(sim.out)                           # an output pad is low from reset until here

levels = [255, 128, 0, 64, 32]                 # five dimmer channels
dmx.send(levels)
while not dmx.idle():
    sim.run(1000)
sim.run(2000)

line = sim.line(PIN)[begin::50]                    # one sample per microsecond
frames = decode_dmx(line)
print("\nreceived:", frames)
assert frames == [[0] + levels]

low = line.index(0)
high = line.index(1, low)
start = line.index(0, high)
print(f"break {high - low} us, mark after break {start - high} us")

out = sys.argv[1] if len(sys.argv) > 1 else "dmx.vcd"
sim.write_vcd(out, names={PIN: "dmx"})
print("waveform written to", out)
