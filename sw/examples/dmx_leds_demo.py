#!/usr/bin/env python3
"""A lighting desk drives an LED strip, with nothing but the chip between
them and no host once it is set up.

    cd sw && python3 examples/dmx_leds_demo.py [out.vcd]

DMX512 (the stage lighting bus) comes in on one pin; a WS2812 LED strip
hangs on another. Two of the chip's four machines do it: `dmx_rx` finds the
frames and takes their levels, a FIFO link carries each level to `leds`,
which sends it down the strip. 21 and 4 instructions (dmx_rx.pio). This
script plays a desk's waveform into the reference model and reads the
strip's line as a strip would.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mimic.asm import assemble
from mimic.drivers.dmx import DmxToLeds
from mimic.peers import decode_leds, dmx_line
from mimic.sim import Sim

CLK = 8e6                                      # 8 clocks a microsecond: 32 to a DMX bit, 10 to an LED bit
DMX, LED = 2, 13                               # uio[2] and uo_out[5] on the Tiny Tapeout board

progs = assemble((pathlib.Path(__file__).parent / "dmx_rx.pio").read_text())
for name in ("dmx_rx", "leds"):
    print(progs[name].listing(), "\n")

# three LEDs: red, green, blue (a WS2812 takes green first), then a second frame that dims them
frames = [[0, 0, 255, 0, 255, 0, 0, 0, 0, 255],
          [0, 0, 32, 0, 32, 0, 0, 0, 0, 32]]
wave = dmx_line(frames, cycles_per_bit=32)
state = {"i": -1}


def pads():
    state["i"] += 1
    return (wave[state["i"]] if 0 <= state["i"] < len(wave) else 1) << DMX


sim = Sim(pads=pads)
DmxToLeds(sim.host, 0, progs, DMX, LED, CLK)   # the last thing the host does
state["i"] = -1
begin = len(sim.out)
sim.run(len(wave) + 2000)

strip = decode_leds(sim.line(LED)[begin:], cycles_per_bit=10, reset=400)
print("the desk sent (start code first):", frames)
print("the strip was sent:              ", strip)
assert strip == [f[1:] for f in frames]

out = sys.argv[1] if len(sys.argv) > 1 else "dmx_leds.vcd"
sim.write_vcd(out, names={DMX: "dmx", LED: "leds"}, clk_hz=CLK)
print("waveform written to", out)
