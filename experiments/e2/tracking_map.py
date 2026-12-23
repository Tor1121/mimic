# SPDX-License-Identifier: Apache-2.0
"""Render only measured sender phases and ACK edges from the two receipts."""
import json
from pathlib import Path
import sys
from xml.sax.saxutils import escape

from later import need
from turnaround import gap

INK, SUB, KEEP, GAIN, TICK = "#132f43", "#415f70", "#006d69", "#2d55a5", "#c9d7de"


def render(before, after):
    phases, rates = after["phases_in_32nds"], after["ppm"]
    old = before["verified"]["accepted_phases_by_ppm"]
    need(phases == list(range(1,32,2)) and len(rates) == 15, "Wrong axes")
    need(after["clean_released"] == 240 and after["recovered_from_guarded"] == 120 and
         before["verified"]["clean_released"] == 120 and after["damaged_released"] == 0, "Wrong coverage")
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1064" height="682" viewBox="0 0 1064 682">',
           '<title>USB command recovery with a concurrent Ethernet frame</title>',
           '<desc>All 240 clean commands arrived with edge tracking. The fixed schedule lost 120. '
           'All corrupted copies were rejected. Bars show the observed delay to K in chip clocks.</desc>',
           '<rect width="1064" height="682" fill="white"/>',
           '<g font-family="DejaVu Sans, sans-serif">']

    def label(x, y, s, size=14, color=SUB, anchor="start", bold=False):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{anchor}" '
                   f'font-weight="{700 if bold else 400}">{escape(str(s))}</text>')

    def rect(x, y, width, height, color):
        svg.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height}" fill="{color}"/>')

    label(30, 41, "Edge tracking recovered 120 dropped commands", 26, INK, bold=True)
    label(30, 70, "64-byte USB command and 68-byte Ethernet frame, with the host silent for 8,788 chip clocks", 16)
    for x, color, text in ((30,KEEP,"Delivered by both programs"),(340,GAIN,"Delivered with tracking only")):
        rect(x,92,18,14,color)
        label(x+26,105,text,15,INK)
    label(30,146,"USB ppm",14,INK,bold=True)
    label(118,146,"USB start phase in 32nds of a chip clock",14,INK,bold=True)
    label(682,146,"Tracking reply in 48 MHz clocks",14,INK,bold=True)
    axis = lambda t: 685 + (float(t)-8)*18
    for t in (8,12,16,20,24,26):
        label(axis(t),169,t,13,SUB,"middle")
        rect(axis(t),179,1,401,TICK if t not in (8,26) else INK)
    for j, phase in enumerate(phases):
        label(132+32*j,169,phase,13,SUB,"middle")
    all_gaps = []
    for i, rate in enumerate(rates):
        y = 189+27*i
        label(92,y+5,f"{rate:+,}" if rate else "0",14,INK,"end",rate==0)
        for j, phase in enumerate(phases):
            color = KEEP if phase in old[str(rate)] else GAIN
            rect(118+j*32,y-10,28,20,color)
        row = [gap(p,rate,first) for p,first in zip(phases,after["first_oe_by_phase"][str(rate)],strict=True)]
        low, high = min(row), max(row)
        need(8 <= low <= high <= 26, "Timing limit")
        rect(axis(low),y-2,axis(high)-axis(low),4,KEEP)
        for end in (low, high):
            rect(axis(end)-1,y-6,2,12,KEEP)
        all_gaps.extend(row)
    need(float(min(all_gaps)) == after["minimum"]["chip_clocks"] and
         float(max(all_gaps)) == after["maximum"]["chip_clocks"], "Changed timing bounds")
    label(30,611,"Tracking delivered 240 of 240 clean commands. All 240 corrupted commands were blocked.",16,INK,bold=True)
    label(30,638,"Each bar spans the observed delay from the peer’s SE0-to-J edge to the first driven K at one rate.",15)
    label(30,662,"The outer lines mark the 8–26 clock limits. These are digital tests with a constant sender rate.",15)
    return "\n".join([*svg, "</g></svg>", ""])


if __name__ == "__main__":
    root = Path(sys.argv[1])
    Path(sys.argv[2]).write_text(render(*(json.loads((root/(k+".json")).read_bytes())
                                        for k in ("turnaround","tracking-clocks"))))
