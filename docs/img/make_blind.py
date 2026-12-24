#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Draw blind.svg, the picture of every blind trial on the front page.

    python3 docs/img/make_blind.py

The verdicts are read from the result tables of the five rounds, so the
picture shows what those pages say. sw/tests/test_blind_picture.py fails
if they differ. Rounds 4 and 4B were registered with their own scores, so
nothing here adds them to the first three.

Two small marks say more about a miss. Neither changes a verdict or a score."""
from html import escape
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent
ROUNDS = (("Round 1", "held-out.md"), ("Round 2", "held-out-2.md"), ("Round 3", "held-out-3.md"),
          ("Round 4", "held-out-4.md"), ("Round 4B", "held-out-4b.md"))
NAMES = {
    "am230x": "Humidity sensor", "tdm_audio": "TDM audio", "mcs48": "Intel 8048 bus", "em4100": "EM4100 ID card",
    "aud": "Renesas AUD", "ir_irmp": "Infrared remotes", "lpc": "PC LPC bus", "xy2-100": "Laser scanner",
    "sda2506": "Siemens memory", "t55xx": "T55xx radio tag", "maple_bus": "Sega Dreamcast", "ieee488": "GPIB",
    "flexray": "FlexRay", "dcf77": "DCF77 time", "z80": "Z80 bus", "avr_pdi": "AVR PDI",
    "ac97": "AC’97 audio", "caliper": "Caliper", "cec": "HDMI CEC", "cjtag": "cJTAG", "dsi": "DSI lighting",
    "em4305": "EM4305 radio tag", "ir_rc6": "Philips RC6", "ir_sirc": "Sony SIRC", "lfast": "LFAST",
    "microwire": "Microwire", "miller": "Miller code", "morse": "Morse", "pjdl": "PJON", "qi": "Qi charging",
    "rc_encode": "PT2262 remote", "sae_j1850_vpw": "J1850 VPW", "sdq": "TI SDQ", "seven_segment": "7-segment",
    "sle44xx": "Chip card", "stepper_motor": "Stepper motor", "swim": "STM8 SWIM", "tlc5620": "TLC5620 DAC",
    "usb_power_delivery": "USB-C power",
    "Epson": "Epson remote", "Xiaomi": "Xiaomi remote", "XMP": "XMP remote", "Humax 4Phase": "Humax remote",
    "iec": "Commodore IEC", "mipi_rffe": "MIPI RFFE", "fsi": "FSI", "pxx1": "PXX1 radio",
}
# verdict: (mark, legend, colour of the mark, background). The mark's shape carries the meaning, the
# colour repeats it. Shapes, not letters: fonts disagree about a half-filled circle.
CHECK = '<path d="M{0} {1}l3.5 3.5 7 -8" fill="none" stroke="{2}" stroke-width="2.2"/>'
HALF = ('<circle cx="{3}" cy="{1}" r="5" fill="none" stroke="{2}" stroke-width="1.6"/>'
        '<path d="M{3} {4}a5 5 0 0 0 0 10z" fill="{2}"/>')
DASH = '<path d="M{0} {1}h10" stroke="{2}" stroke-width="2.2"/>'
LOOK = {
    "Speaks it": (CHECK, "works in full", "#006c10", "#dff3e2"),
    "Speaks part of it": (HALF, "works in part", "#7a5200", "#fdeecb"),
    "Not done": (DASH, "no result", "#52514e", "#ecebe7"),
}
# Misses that worked on a later try. The writer then knew the first result, so
# the try was not blind. Each name leads to the page and the words that say it.
LATER = {
    "caliper": ("docs/held-out-3.md", "The pinned decoders read 9 with the bottom bar and the distances"),
    "seven_segment": ("docs/held-out-3.md", "All ten digits decode with a closed 9"),
    "Epson": ("docs/held-out-4.md", "recovered all three seeded presses each for Epson, Xiaomi and Humax 4Phase"),
    "Xiaomi": ("docs/held-out-4.md", "recovered all three seeded presses each for Epson, Xiaomi and Humax 4Phase"),
    "Humax 4Phase": ("docs/held-out-4.md", "recovered all three seeded presses each for Epson, Xiaomi and Humax 4Phase"),
    "pxx1": ("docs/held-out-4b.md", "the decoder read pxx1 model IDs 55, 22 and 62"),
}
# Misses we caused: the document or the instructions we gave the writer were wrong or incomplete.
OURS = {
    "xy2-100": ("docs/held-out-3.md", "a document that would not open and a document for another format"),
    "caliper": ("docs/held-out-3.md", "The document was the organising session's choice"),
    "Epson": ("docs/held-out-4.md", "We omitted that instruction"),
    "Xiaomi": ("docs/held-out-4.md", "We omitted that instruction"),
    "Humax 4Phase": ("docs/held-out-4.md", "We omitted that instruction"),
    "pxx1": ("docs/held-out-4b.md", "This was our reference error"),
}
AGAIN = ('<path d="M{0} {1}m9.2 -2.6a5 5 0 1 0 .6 4" fill="none" stroke="#1d4f91" stroke-width="1.8"/>'
         '<path d="M{0} {1}m10.6 -6v4.6h-4.6z" fill="#1d4f91"/>')
FAULT = ('<path d="M{0} {1}m5 -6l6 11h-12z" fill="none" stroke="#a3260f" stroke-width="1.5" stroke-linejoin="round"/>'
         '<path d="M{0} {1}m5 -2.4v3.6m0 1.2v1.4" stroke="#a3260f" stroke-width="1.5"/>')
NOTES = ((LATER, AGAIN, "worked on a later try, not blind"), (OURS, FAULT, "missed through our own mistake"))
WIDTH, LEFT, TOP, HIGH, GAP, SIZE = 838, 132, 98, 28, 6, 14
ACROSS, CELL = 4, 168


def verdicts(page):
    """(name, final verdict) of each row of the page's results. The organiser's
    verdict is the last one in a row and stands in bold."""
    out = []
    for line in (DOCS / page).read_text().partition("\n## Results")[2].splitlines():
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if not cells:
            continue
        name = re.match(r"(?:`([^`]+)`|\[([^]]+)\]\(\.\./verif/heldout/runs4)", cells[0])
        bold = [m for c in cells[1:3] for m in re.findall(r"^\*\*([^*]+)\*\*", c) if m in LOOK or m == "Does not fit"]
        if name and bold:
            out.append((name.group(1) or name.group(2), bold[-1]))
    return out


def sign(mark, x, y, ink):
    """The mark in a box of ten by ten whose left edge is x and whose middle is y."""
    return mark.format(x, y, ink, x + 5, y - 5)


def draw():
    rows = [(title, verdicts(page)) for title, page in ROUNDS]
    body, y = [], TOP
    for title, results in rows:
        full = sum(v == "Speaks it" for _, v in results)
        body.append(f'<text x="16" y="{y + 19}" font-weight="bold" fill="#222222">{title}</text>')
        body.append(f'<text x="16" y="{y + 36}" font-size="12" fill="#52514e">{full} of {len(results)} in full</text>')
        for k, (name, verdict) in enumerate(results):
            mark, _, ink, paper = LOOK[verdict]
            x, top = LEFT + k % ACROSS * (CELL + GAP), y + k // ACROSS * (HIGH + GAP)
            body.append(f'<rect x="{x}" y="{top}" width="{CELL}" height="{HIGH}" rx="5" fill="{paper}"/>'
                        f'{sign(mark, x + 9, top + 14, ink)}'
                        f'<text x="{x + 26}" y="{top + 19}" fill="#222222">{escape(NAMES[name])}</text>')
            right = x + CELL - 17
            for names, note, _ in NOTES:
                if name in names:
                    body.append(note.format(right, top + 14))
                    right -= 16
        y += max(-(-len(results) // ACROSS) * (HIGH + GAP), 42) + 10
    head = ['<text x="16" y="26" font-size="17" font-weight="bold" fill="#222222">Protocols we did not pick</text>']
    x = 16
    for mark, legend, ink, _ in LOOK.values():
        head.append(f'{sign(mark, x, 47, ink)}'
                    f'<text x="{x + 17}" y="52" fill="#222222">{legend}</text>')
        x += 17 + 8 * len(legend) + 16
    x = 16
    for _, note, legend in NOTES:
        head.append(f'{note.format(x, 71)}<text x="{x + 17}" y="76" fill="#222222">{legend}</text>')
        x += 17 + 7 * len(legend) + 24
    return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {y}" font-family="sans-serif" '
                      f'font-size="{SIZE}">', f'<rect width="{WIDTH}" height="{y}" fill="#ffffff"/>', *head, *body, "</svg>"]) + "\n"


if __name__ == "__main__":
    (HERE / "blind.svg").write_text(draw())
