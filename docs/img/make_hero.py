#!/usr/bin/env python3
"""Draw the picture at the top of the README: four protocols on one chip at
the same moment. The wires are those of web/front/data.json, which
web/front/make.py takes from the model of the chip.

    python3 docs/img/make_hero.py             # writes docs/img/hero.svg
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
W, LEFT, RIGHT, TOP = 1200, 236, 40, 92
START = 4300                                        # the picture leaves out the quiet beginning
HIGH, STEP, GAP = 26, 38, 22                        # a wire's swing, the next wire, the next protocol
ROWS = {"UART": ("Serial port", "UART", "#ff6b63"), "SPI": ("SPI device", "clock and data", "#6ea0ff"),
        "DMX, stage lights": ("Stage lights", "DMX512", "#ffc233"),
        "PS/2, a keyboard": ("Keyboard", "PS/2, clock and data", "#2fd48a")}


def draw():
    four = json.loads((ROOT / "web/front/data.json").read_text())["four"]
    n = four["length"]

    def x(t):
        return round(LEFT + max(t - START, 0) / (n - START) * (W - LEFT - RIGHT), 1)
    out, y = [], TOP
    for row in four["rows"]:
        name, kind, colour = ROWS[row["name"]]
        middle = y + ((len(row["wires"]) - 1) * STEP + HIGH) / 2
        out.append(f'<text x="40" y="{middle - 1:g}" font-size="21" font-weight="700" fill="#f1f3f6">{name}</text>')
        out.append(f'<text x="40" y="{middle + 20:g}" font-size="15" fill="{colour}">{kind}</text>')
        for _, wire in row["wires"]:
            level = {1: y, 0: y + HIGH}
            before = [v for t, v in wire if t <= START][-1]
            path = f"M{LEFT} {level[before]}"
            for t, v in wire:
                if t > START:
                    path += f"H{x(t)}V{level[v]}"
            out.append(f'<path d="{path}H{W - RIGHT}" fill="none" stroke="{colour}" stroke-width="3" stroke-linejoin="round"/>')
            y += STEP
        y += GAP
    time = f"{(n - START) / four['clock_mhz']:.0f} µs"
    height = y + 34
    head = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" role="img" '
            'font-family="Inter, Segoe UI, Helvetica, Arial, sans-serif">',
            "<title>One chip speaks UART, SPI, DMX512 and PS/2 at the same moment</title>",
            f'<rect width="{W}" height="{height}" rx="20" fill="#0b0d12"/>',
            '<text x="40" y="52" font-size="28" font-weight="800" fill="#ffffff">One chip, four protocols, the same moment</text>',
            f'<text x="{W - RIGHT}" y="{height - 22}" font-size="15" text-anchor="end" fill="#a9b0ba">{time}, simulated at 48 MHz</text>']
    return "\n".join(head + out + ["</svg>"]) + "\n"


if __name__ == "__main__":
    (ROOT / "docs/img/hero.svg").write_text(draw())
