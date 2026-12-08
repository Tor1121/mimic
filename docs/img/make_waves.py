#!/usr/bin/env python3
"""Draw the waveform pictures of docs/demo.md from the runs of
sw/examples/demos.py: what the model of the chip put on its pins, with the
stretches named. Run from anywhere:

    python3 docs/img/make_waves.py            # writes docs/img/wave_<demo>.svg
    python3 docs/img/make_waves.py --check    # fails if a picture in the repository is out of date

Nothing is drawn by hand: a picture changes only if the pins did.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sw" / "examples"))

import demos  # noqa: E402

W, LEFT, RIGHT = 960, 104, 16
ROW_H, ROW_GAP, TOP = 30, 20, 52
COLOUR = {"them": "#30589c", "us": "#b3541e", "note": "#5f6b7a", "stuff": "#8a6d00", "gap": "#b3541e"}
CHAR = 5.9                                      # the width of a character of an 11 px label, near enough


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def wrap(text, width):
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    return lines + [line]


def draw(pic):
    n = len(pic.rows[0][1])
    scale = (W - LEFT - RIGHT) / n

    def x(t):
        return LEFT + t * scale

    rows_h = len(pic.rows) * ROW_H + (len(pic.rows) - 1) * ROW_GAP
    band_top, band_bot = TOP - 8, TOP + rows_h + 8

    # labels under the waves, on as many lines as it takes for none to overlap
    named = sorted((s for s in pic.spans if s[2] and s[3] not in ("stuff", "gap")), key=lambda s: s[0])
    lines, placed = [], []
    for a, b, label, kind in named:
        mid, half = (x(a) + x(b)) / 2, len(label) * CHAR / 2
        mid = min(max(mid, LEFT + half), W - RIGHT - half)
        for k, right_edge in enumerate(lines):
            if mid - half > right_edge + 10:
                lines[k] = mid + half
                break
        else:
            k = len(lines)
            lines.append(mid + half)
        placed.append((a, b, label, kind, mid, k))
    label_top = band_bot + 16
    foot = wrap(pic.foot, 150) if pic.foot else []
    us = pic.clk_hz and n / pic.clk_hz * 1e6
    foot_top = label_top + 16 * len(lines) + 10
    H = foot_top + 15 * (len(foot) + 1) + 6

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}" font-family="sans-serif" font-size="11">',
           f'<rect width="{W}" height="{H:.0f}" fill="#ffffff"/>',
           f'<text x="{RIGHT}" y="24" font-size="14" fill="#222222">{esc(pic.title)}</text>']
    for a, b, label, kind in pic.spans:
        colour = COLOUR[kind]
        if kind == "gap":                       # a time worth pointing at: a bracket above the waves
            y = band_top - 4
            out.append(f'<path d="M{x(a):.1f},{y + 4}V{y}H{x(b):.1f}V{y + 4}" fill="none" stroke="{colour}" stroke-width="1.2"/>')
            continue
        if kind == "stuff":
            out.append(f'<rect x="{x(a):.1f}" y="{band_top}" width="{x(b) - x(a):.1f}" height="{band_bot - band_top}" '
                       f'fill="{colour}" opacity="0.28"/>')
            out.append(f'<text x="{(x(a) + x(b)) / 2:.1f}" y="{band_top - 3}" text-anchor="middle" fill="{colour}">{esc(label)}</text>')
            continue
        out.append(f'<rect x="{x(a):.1f}" y="{band_top}" width="{x(b) - x(a):.1f}" height="{band_bot - band_top}" '
                   f'fill="{colour}" opacity="{0.16 if kind == "us" else 0.09}"/>')
        out.append(f'<line x1="{x(a):.1f}" x2="{x(a):.1f}" y1="{band_top}" y2="{band_bot}" stroke="{colour}" '
                   f'stroke-width="0.8" stroke-dasharray="3,3"/>')
    for a, b, label, kind, mid, k in placed:
        colour, y = COLOUR[kind], label_top + 16 * k
        cx = (x(a) + x(b)) / 2
        out.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{band_bot}" y2="{y - 11}" stroke="{colour}" stroke-width="0.8"/>')
        weight = ' font-weight="bold"' if kind == "us" else ""
        out.append(f'<text x="{mid:.1f}" y="{y}" text-anchor="middle" fill="{colour}"{weight}>{esc(label)}</text>')

    for r, (name, samples) in enumerate(pic.rows):
        top = TOP + r * (ROW_H + ROW_GAP)
        level = {1: top, 0: top + ROW_H, None: top + ROW_H / 2}
        out.append(f'<text x="{LEFT - 10}" y="{top + ROW_H / 2 + 4}" text-anchor="end" fill="#222222" font-size="12">{esc(name)}</text>')
        t = 0
        while t < len(samples):                 # one path per driven stretch, a dashed line where nobody drives
            u = t
            while u < len(samples) and (samples[u] is None) == (samples[t] is None):
                u += 1
            if samples[t] is None:
                out.append(f'<line x1="{x(t):.1f}" x2="{x(u):.1f}" y1="{level[None]}" y2="{level[None]}" stroke="#9aa3ad" '
                           f'stroke-width="1" stroke-dasharray="2,3"/>')
            else:
                path = [f"M{x(t):.1f},{level[samples[t]]}"]
                for v in range(t + 1, u):
                    if samples[v] != samples[v - 1]:
                        path.append(f"H{x(v):.1f}V{level[samples[v]]}")
                path.append(f"H{x(u):.1f}")
                out.append(f'<path d="{"".join(path)}" fill="none" stroke="#111111" stroke-width="1.4"/>')
            t = u

    y = foot_top
    for line in foot:
        y += 15
        out.append(f'<text x="{RIGHT}" y="{y}" fill="#444444">{esc(line)}</text>')
    y += 15
    out.append(f'<text x="{RIGHT}" y="{y}" fill="#777777">{us:,.0f} microseconds across, from the software model of the chip '
               f'(sw/examples/demos.py); one clock is {1e9 / pic.clk_hz:.1f} ns</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv):
    check = "--check" in argv
    stale = []
    for name, demo in demos.DEMOS.items():
        _, _, pic = demo(say=lambda *a: None)
        svg = draw(pic)
        path = ROOT / "docs" / "img" / ("wave_%s.svg" % name)
        if check:
            if not path.exists() or path.read_text() != svg:
                stale.append(path.name)
        else:
            path.write_text(svg)
            print("wrote", path.relative_to(ROOT))
    if stale:
        sys.exit("out of date: %s (run docs/img/make_waves.py)" % ", ".join(stale))


if __name__ == "__main__":
    main(sys.argv[1:])
