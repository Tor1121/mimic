# SPDX-License-Identifier: Apache-2.0
"""Draw an evidence figure from four captured jobs, without a simulator or a GUI."""
from argparse import ArgumentParser
import gzip
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
N = 8788
CASES = ("clean", "usb", "eth", "both")
INK, SUB, RULE = "#132f43", "#415f70", "#c9d7de"
ETH, USB, DUO, TX = "#006d69", "#2d55a5", "#a64b00", "#783c89"


def read(root, name):
    report = json.loads((root / "summary.json").read_text())[name]
    stream = gzip.decompress((root / name / "job.bin.gz").read_bytes())
    tape = gzip.decompress((root / name / "shifts.txt.gz").read_bytes())
    assert hashlib.sha256(stream).hexdigest() == report["trace_sha256"]
    assert hashlib.sha256(tape).hexdigest() == report["shifts_sha256"]
    assert len(stream) == 16 * report["clocks"]
    # The first K of the OUT token is 333 clocks after the idle interval begins.
    start = next(i for i, data in enumerate(stream[0::16]) if data & 12 == 4) - 333
    assert start > 0 and start + N <= report["clocks"]
    run = stream[16*start:16*(start+N)]
    assert not any(flags & 6 for flags in run[4::16])
    serial = [v & 1 for v in run[11::16]]
    ack = [i for i, value in enumerate(run[12::16]) if value & 12]
    assert ack == ([] if name in ("usb", "both") else list(range(2692, 2769)))
    if name == "clean":
        first = serial.index(0)
        assert first == 2966
        for i in range(64):
            pos = first + 81*i + 2*(i//4)
            bits = serial[pos:pos+80:8]
            assert bits[0] == 0 and bits[-1] == 1 and serial[pos:pos+80] == [v for v in bits for _ in range(8)]
    else:
        assert all(serial)
    events = [{}, {}]
    for line in tape.decode().splitlines():
        parts = line.split()
        t = int(parts[0]) - start
        for lane in (0, 1):
            if parts[1+lane] == "1":
                assert 0 <= t < N and t not in events[lane]
                events[lane][t] = (int(parts[3+lane]), parts[5+lane], parts[7+lane], int(parts[9+lane]))
    common = sorted(set(events[0]) & set(events[1]))
    assert [len(e) for e in events] == report["shifted"] == [544, 528]
    assert len(common) == report["both"] == (99 if name in ("eth", "both") else 102)
    assert [common[0]+start, common[-1]+start] == [report["first"], report["last"]]
    ends = [event[max(event)] for event in events]
    assert [v[2] for v in ends] == report["registers"]
    assert [v[3] for v in ends] == [name not in ("eth", "both"), name not in ("usb", "both")]
    return events, common, ack, serial, ends


def draw(rows):
    (a, b), both, ack, serial, _ = rows["clean"]
    # Holding the other wire constant must preserve this lane's entire
    # schedule, sampled bits, transitions and verdicts, on both inputs.
    assert a == rows["usb"][0][0] and b == rows["eth"][0][1]
    assert rows["both"][0] == [rows["eth"][0][0], rows["usb"][0][1]]
    bad = rows["eth"][0][0]
    displacements = [t-u for t, u in zip(a, bad, strict=True)]
    assert max(map(abs, displacements)) == 1 and sum(map(abs, displacements)) == 38
    assert [i for i,(x,y) in enumerate(zip(a.values(), bad.values(), strict=True)) if x[0]!=y[0]] == [336]
    assert (a[2621][0], b[2621][0]) == (0, 1) and 2625 in both
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 776" width="1160" height="776" role="img" aria-labelledby="title desc">',
           '<title id="title">Two independent CRCs at 48 MHz</title>',
           '<desc id="desc">In 8788 host-silent clocks the CRCs shift together 102 times. Clock 2621 takes different bits. An error on either link blocks all serial output.</desc>']
    def text(x, y, value, size=17, color=INK, bold=False, anchor="start", mono=False):
        family = "DejaVu Sans Mono,monospace" if mono else "DejaVu Sans,sans-serif"
        out.append(f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}" text-anchor="{anchor}">{escape(str(value))}</text>')
    def rect(x, y, w, h, color, r=0):
        out.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" rx="{r}" fill="{color}"/>')
    def path(d, color, w=1):
        out.append(f'<path d="{d}" stroke="{color}" stroke-width="{w}" fill="none"/>')
    def scale(t):
        return 192 + t * 914/N
    rect(0, 0, 1160, 776, "#ffffff")
    text(42, 36, "E2    /    48 MHz    /    PORTABLE COMMAND", 15, SUB, True)
    text(42, 80, f"Both CRCs shifted on {len(both)} shared clock edges", 33, INK, True)
    text(42, 111, "No host reads or writes during 8,788 clocks. The USB OUT token starts at clock 333.", 18, SUB)
    for t in (0, 2000, 4000, 6000, 8000, N):
        x = scale(t)
        rect(x, 156, 1, 147, RULE)
        text(round(x), 147, f"{t:,}", 14, SUB, False, "middle")
    for i, (name, ticks, label, color) in enumerate((
        ("Ethernet", a, "544 shifts", ETH), ("USB", b, "528 shifts", USB),
        ("Both", both, "102 shared edges", DUO))):
        y = 175 + i*35
        text(42, y+6, name, 18, color, True)
        rect(192, y-1, 914, 2, "#dfe8ed")
        path("".join(f"M{scale(t):.2f} {y-10}v20" for t in ticks), color, 1.4 if i == 2 else .9)
        text(555, y+5, label, 16, color, True)
    text(42, 292, "Serial output", 18, TX, True)
    x = scale(serial.index(0))
    text(round(x-14), 293, "First byte at 2,966", 15, TX, True, "end")
    # Group low samples into spans. Keep high samples implicit on the idle line.
    d = [f"M{scale(0)} 275"]
    previous = 1
    for i, bit in enumerate(serial):
        if bit != previous:
            d.append(f"H{scale(i):.2f}V{275 if bit else 296}")
            previous = bit
    d.append(f"H{scale(N)}")
    path("".join(d), TX, 1.1)
    text(1108, 326, "64 bytes at 6 Mbaud", 15, TX, True, "end")
    rect(42, 344, 1066, 1, RULE)
    text(42, 381, "At clock 2,621 the inputs differ", 23, INK, True)
    text(42, 407, "Each filled square shows one input bit. An empty square means no shift.", 16, SUB)
    for j, t in enumerate(range(2613, 2634)):
        x = 166 + 27*j
        if t in both:
            rect(x-2, 421, 27, 100, "#ffe8d1", 3)
        if j % 4 == 0:
            text(x+11, 441, f"{t:,}", 14, DUO if t in both else SUB, t in both, "middle")
        for lane, event in enumerate((a, b)):
            y = 450+35*lane
            rect(x, y, 23, 27, (ETH, USB)[lane] if t in event else "#e6eef2", 3)
            if t in event:
                text(x+11, y+20, event[t][0], 17, "#ffffff", True, "middle", True)
    for i, (name, event, color) in enumerate((("Ethernet", a, ETH), ("USB", b, USB))):
        text(42, 470+35*i, name, 17, color, True)
        _, before, after, _ = event[2621]
        text(771, 470+35*i, f"{before.upper()}  →  {after.upper()}", 20, color, True, mono=True)
    text(771, 441, "Register before and after 2,621", 16, SUB, True)
    rect(42, 542, 1066, 1, RULE)
    columns = (42, 310, 519, 727, 942)
    for x, name in zip(columns, ("Input fault", "Ethernet FCS", "USB CRC", "USB ACK", "Serial output")):
        text(x, 571, name, 16, SUB, True)
    for i, (case, name) in enumerate(zip(CASES, ("None", "USB check bit", "Ethernet data bit", "Both faults"))):
        _, _, response, signal, ends = rows[case]
        y = 602+32*i
        if not i % 2:
            rect(31, y-22, 1090, 32, "#f0f5f7", 3)
        text(columns[0], y, name)
        for j, v in enumerate(ends):
            text(columns[j+1], y, "Pass" if v[3] else "Fail", 17, ETH if v[3] else "#a63727", True)
        text(columns[3], y, "Sent" if response else "None")
        text(columns[4], y, "Idle" if all(signal) else "64 bytes", 17, TX if not all(signal) else INK, not all(signal))
    rect(42, 729, 1066, 1, RULE)
    text(42, 757, "Clock 0 follows setup. The USB remainder is left-aligned. Board timing and electrical compliance remain untested.", 15, SUB)
    return "\n".join(out + ["</svg>"])+"\n"


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    args.out.write_text(draw({c: read(args.folder, c) for c in CASES}))
