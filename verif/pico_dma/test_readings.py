"""The board's log of December 28, 2026, against the page that quotes it."""

import re
from pathlib import Path

import results


def test_the_page_says_what_the_board_measured():
    here = Path(__file__).parent
    rows = results.parse((here / "readings-2026-12-28.txt").read_text())
    page = (here / "../../docs/pico-dma.md").read_text(encoding="utf-8")
    names = {
        "UART, 1,000 bytes": "uart",
        "SPI, 1,000 bytes": "spi",
        "Record 16 pins, 1,000 samples": "record",
        "Record 16 pins until full": "capacity",
        "Ethernet, 1,000 bytes plus CRC-32": "eth",
        "I²C pointer and four-byte read": "memory",
        "Fixed Ethernet ping": "ping",
        "CAN, eight data bytes": "can",
        "USB low speed, SETUP + DATA0": "ls",
        "USB full speed, SETUP + DATA0": "fs",
    }
    for name, job in names.items():
        cells = next(x for x in page.splitlines() if x.startswith(f"| {name} |")).split("|")
        clocks, replies = [], []
        for mhz in (48, 125):
            if job in results.USB:
                key = results.best(rows, job, (mhz,))[1:]
            else:
                key = ("base", 0)
            clocks.append(results.costs(rows[job, mhz, 0, *key])[5 if job in results.USB else 1])
            if job in results.LIMITS:
                replies.append(max(results.times(rows[job, mhz, k, *key], mhz)[2] for k in (0, 1)))
        said = re.findall(r"[\d,]+", cells[2])
        assert [int(x.replace(",", "")) for x in said] == [round(float(x)) for x in clocks], name
        if replies:
            said = [float(x) for x in re.findall(r"[\d.]+", cells[4])]
            assert said == [float(f"{float(x) + 1e-9:.3f}") for x in replies], name
    lines = page[page.index("| Version | 48 MHz") :].splitlines()[2:8]
    order = [(m, b) for m in ("normal", "high", "poll") for b in (32, 16)]
    for line, (mode, bits) in zip(lines, order):
        for mhz, cell in zip((48, 125), line.split("|")[2:4]):
            pair = [rows["fs", mhz, k, mode, bits] for k in (0, 1)]
            said = [float(x) for x in re.findall(r"\d\.\d+", cell)]
            assert said == [float(f"{d['max'] / mhz + 1e-9:.3f}") for d in pair], (mode, bits, mhz)
            assert {d["late"] for d in pair} == ({10000} if "all late" in cell else {0})
