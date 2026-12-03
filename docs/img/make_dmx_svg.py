#!/usr/bin/env python3
"""Draw docs/img/dmx.svg from the reference model: the DMX512 frame of
docs/tutorial.md, as the pin carries it.  Run from the repository root."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sw"))

from mimic.asm import assemble_one
from mimic.drivers.dmx import DmxTx
from mimic.sim import Sim

PIN = 13
LEVELS = [255, 128, 0]

sim = Sim(spi=True)
dmx = DmxTx(sim.host, 0, assemble_one((ROOT / "sw/examples/dmx_tx.pio").read_text()), PIN)
sim.run(1500)
begin = len(sim.out)
dmx.send(LEVELS)
while not dmx.idle():
    sim.run(1000)
sim.run(1500)
line = sim.line(PIN)[begin - 1000::50]                  # one sample per microsecond
t_break = line.index(0)
t_mark = line.index(1, t_break)
t_slot0 = line.index(0, t_mark)

W, H, X0, Y_HI, Y_LO = 960, 190, 20, 70, 120
scale = (W - 2 * X0) / len(line)


def x(t):
    return X0 + t * scale


path = [f"M{x(0):.1f},{Y_HI if line[0] else Y_LO}"]
for t in range(1, len(line)):
    if line[t] != line[t - 1]:
        path.append(f"H{x(t):.1f}V{Y_HI if line[t] else Y_LO}")
path.append(f"H{x(len(line)):.1f}")

spans = [(t_break, t_mark, "break, 89 us", "#b3541e"), (t_mark, t_slot0, "mark, 12 us", "#2a7a4b")]
names = ["start code 0x00"] + [f"slot {i + 1}: {v}" for i, v in enumerate(LEVELS)]
for i, name in enumerate(names):
    spans.append((t_slot0 + 44 * i, t_slot0 + 44 * (i + 1), name, "#30589c" if i % 2 == 0 else "#6a4aa0"))

out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="12">',
       f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
       f'<text x="{X0}" y="24" font-size="14" fill="#222222">DMX512 frame on uo_out[5], from the reference model '
       f'(1 state machine cycle = 1 us)</text>']
for k, (a, b, label, colour) in enumerate(spans):
    out.append(f'<rect x="{x(a):.1f}" y="{Y_HI - 8}" width="{x(b) - x(a):.1f}" height="{Y_LO - Y_HI + 16}" '
               f'fill="{colour}" opacity="0.10"/>')
    out.append(f'<line x1="{x(a):.1f}" x2="{x(a):.1f}" y1="{Y_HI - 8}" y2="{Y_LO + 14}" stroke="{colour}" '
               f'stroke-width="1" stroke-dasharray="3,3"/>')
    ty = Y_LO + 30 + 16 * (k % 2)
    out.append(f'<text x="{(x(a) + x(b)) / 2:.1f}" y="{ty}" text-anchor="middle" fill="{colour}">{label}</text>')
out.append(f'<path d="{"".join(path)}" fill="none" stroke="#111111" stroke-width="1.6"/>')
out.append(f'<text x="{x(0):.1f}" y="{Y_HI - 14}" fill="#555555">idle (high)</text>')
out.append(f'<text x="{x(len(line)):.1f}" y="{Y_HI - 14}" text-anchor="end" fill="#555555">'
           f'each slot: start bit, 8 data bits LSB first, 2 stop bits = 44 us</text>')
out.append("</svg>")
(ROOT / "docs/img/dmx.svg").write_text("\n".join(out) + "\n")
print(f"break {t_mark - t_break} us, mark {t_slot0 - t_mark} us, {len(line)} us drawn")
