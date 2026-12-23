# SPDX-License-Identifier: Apache-2.0
"""Render the reviewed DEF at its true aspect ratio, with a profile-latch detail."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import re
from xml.sax.saxutils import escape

from footprints import read, need
from physical import dev4, load, review

INK, MUTED, RULE = "#112f45", "#415f70", "#b5cdd8"
BASE, AUX, CORE, GAP = "#00645d", "#bc4600", "#9ebecf", "#edf4f7"


def artwork(def_text, geometry, label, fingerprint):
    (width, height), rows, cells = geometry
    w, h = width/1000, height/1000
    need((w, h) == (1724.16, 710.64), "Different die")
    groups, profile = defaultdict(list), []
    active = 0
    for name, (x, y, dx, dy, _, kind) in cells.items():
        if kind == "BLOCK":
            mx, my, mw, mh = (v/1000 for v in (x, y, dx, dy))
            continue
        if kind == "CORE SPACER":
            continue
        active += 1
        color = BASE if name.startswith("u_core.u_crc.") else (
            AUX if name.startswith("u_core.u_aux_crc.") else CORE)
        if color != CORE:
            profile.append((x, y, x+dx, y+dy))
        need(x%480 == 0 and y%3780 == 0, "Unexpected site")
        groups[color, y//3780].append((x//480, (x+dx)//480))
    need(len(profile) == 396, "Missing latches")
    lines = defaultdict(list)
    for (color, y), spans in sorted(groups.items()):
        merged = []
        for x, end in sorted(spans):
            if merged and merged[-1][1] == x:
                merged[-1][1] = end
            else:
                merged.append([x, end])
        for x, end in merged:
            lines[color].append(f"M{x} {y}h{end-x}v1H{x}Z")
    power = def_text.split("\nSPECIALNETS ")[1].split("END SPECIALNETS")[0]
    strips = set()
    for vals in re.findall(r"Metal4 (\d+) \+ SHAPE STRIPE \( (\d+) (\d+) \) \( (\d+) (\d+) \)", power):
        size, x, lo, x2, hi = (int(v)/1000 for v in vals)
        if mx < x < mx+mw and x == x2 and lo <= my and hi >= my+mh:
            strips.add((x-size/2, size))
    need(len(strips) == 22, "Unexpected number of SRAM stripes")

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           'width="1320" height="1032" viewBox="0 0 1320 1032" role="img" aria-labelledby="title desc">',
           '<title id="title">E2 cell placement</title>',
           '<desc id="desc">All occupied non-spacer cell sites and the SRAM. The detail shows the '
           'two sets of CRC profile latches at the same scale as each other.</desc>']

    def text(x, y, s, size=18, color=INK, weight=400, align="start"):
        svg.append(f'<text x="{x:.3f}" y="{y:.3f}" fill="{color}" font-size="{size}" '
                   f'font-weight="{weight}" font-family="DejaVu Sans, sans-serif" '
                   f'text-anchor="{align}">{escape(s)}</text>')

    def rect(x, y, a, b, fill, style=""):
        svg.append(f'<rect x="{x:.3f}" y="{y:.3f}" width="{a:.3f}" height="{b:.3f}" fill="{fill}" {style}/>')

    def show(x, y, z, x0=0., y0=0.):
        svg.append(f'<use xlink:href="#placement" transform="translate({x:.4f} {y:.4f}) '
                   f'scale({z:.9f} {-z:.9f}) translate({-x0:.4f} {-y0:.4f})"/>')

    svg.append('<defs><g id="placement">')
    rect(0, 0, w, h, GAP)
    rect(mx, my, mw, mh, INK)
    for x, dx in sorted(strips):
        rect(x, my, dx, mh, "#547688")
    svg.append('<g transform="scale(.48 3.78)">')
    for color in (CORE, BASE, AUX):
        svg.append(f'<path fill="{color}" d="{"".join(lines[color])}"/>')
    svg.append('</g></g><clipPath id="zoom"><rect x="48" y="716" width="640" height="252"/></clipPath></defs>')
    rect(0, 0, 1320, 1032, "#ffffff")
    text(48, 55, "E2 cell placement", 35, INK, 700)
    text(1272, 53, label, 20, MUTED, 600, "end")
    text(48, 94, f"{active:,} non-spacer cells  ·  {len(rows)} rows  ·  1,724.16 × 710.64 µm", 20, MUTED)
    text(1272, 94, "DEF   " + fingerprint[:16], 16, MUTED, 400, "end")
    scale = 1224/w
    bottom = 122 + h*scale
    show(48, bottom, scale)
    rect(48, 122, 1224, h*scale, "none", f'stroke="{RULE}"')
    cx, cy = 48 + (mx+mw/2)*scale, bottom-(my+mh/2)*scale
    rect(cx-75, cy-31, 150, 62, INK)
    text(cx, cy-3, "SRAM", 21, "#fff", 700, "middle")
    text(cx, cy+18, "1,024 × 16", 15, "#fff", 400, "middle")
    a, b, c, d = zip(*profile)
    x1, y1, x2, y2 = min(a)/1000, min(b)/1000, max(c)/1000, max(d)/1000
    z = min(624/(x2-x1), 236/(y2-y1))
    x0 = max(0., min(w-640/z, (x1+x2)/2-320/z))
    y0 = max(0., min(h-252/z, (y1+y2)/2-126/z))
    rect(48+x0*scale, bottom-(y0+252/z)*scale, 640/z*scale, 252/z*scale, "none",
         f'stroke="{INK}" stroke-width="2" stroke-dasharray="8 4"')
    text(48, 688, "CRC configuration storage", 25, INK, 700)
    text(688, 687, f"{z/scale:.2f}× detail", 17, MUTED, 400, "end")
    svg.append('<g clip-path="url(#zoom)">')
    show(48, 968, z, x0, y0)
    svg.append('</g>')
    rect(48, 716, 640, 252, "none", f'stroke="{RULE}"')
    for i, (color, title, desc) in enumerate([
        (BASE, "Primary CRC", "198 profile latches   ·   Ethernet in this job"),
        (AUX, "Auxiliary CRC", "198 profile latches   ·   USB in this job"),
        (CORE, "Other active cells", "Includes both engines’ shift and control logic"),
    ]):
        ypos = 739 + i*86
        rect(732, ypos-17, 23, 17, color)
        text(772, ypos, title, 21, color if color != CORE else INK, 700)
        text(772, ypos+28, desc, 17, MUTED)
    text(48, 1008, "Blank sites include spacers. The SRAM shows its 22 supply stripes. Signal wires are omitted.",
         16, MUTED)
    svg.append("</svg>")
    return "\n".join(svg)+"\n"


def render(work):
    record = review(work)
    need(record == load(work/"evidence/e2.json"), "Changed physical review")
    final = work/"chip/runs/wokwi/final"
    tech = Path(load(work/"evidence/kit.json")["root"]) / dev4.PDK
    design, = (final/"def").glob("*.def")
    netlist, = (final/"nl").glob("*.nl.v")
    stats, geometry = read(design, netlist, tech, dev4.LEF)
    need(stats == record["footprints"], "Changed placement")
    label = f'{record["initial"]}% initial density   ·   {record["clock_ns"]:.6f} ns'
    return artwork(design.read_text(), geometry, label, stats["sha256"]["def"])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    args.output.write_text(render(args.work.resolve()))
