# SPDX-License-Identifier: Apache-2.0
"""Audit the offline D3Y table and filtered exports against the individual records."""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

from board import CURRENT, LEDGER, render


def check(page, html, pictures):
    text = html.read_text()
    assert text == render(current=True)
    errors = []
    page.on("pageerror", lambda msg: errors.append(str(msg)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("request", lambda req: errors.append(req.url) if not req.url.startswith("blob:") else None)
    page.set_default_timeout(120_000)
    page.set_content(text)
    click, read, select = page.click, page.inner_text, page.select_option
    hdr, *data = CURRENT.read_text().splitlines()
    assert len(data) == 1036
    old = LEDGER.read_text().splitlines()[1:]
    attached = old[:623] + data[-92:]
    fields = [line.split("\t") for line in data]
    assert data[:-92] == old and all(r[1] == "D3Y" for r in fields[-92:])

    def rows(table):
        expected = "\n".join([hdr, *table]) + "\n"
        with page.expect_download() as event:
            click("#save")
        assert event.value.suggested_filename == "measurements.tsv"
        assert event.value.path().read_bytes() == expected.encode()
        n = len(table)
        assert page.locator("tbody tr").count() == min(n, 24)
        assert read("#rows") == f"1–{min(n, 24)} of {n}"

    def sizes(scene, widths):
        for width in widths:
            page.set_viewport_size({"width": width, "height": 960})
            assert page.locator("body").evaluate("e=>e.scrollWidth") <= width
            extra = page.evaluate("""() => Array.from(document.querySelectorAll('td, th, button, label'),
              el=>el.scrollWidth>el.clientWidth+1?el.outerHTML.slice(0,100):"").filter(Boolean)""")
            assert not extra, (width, extra[:3])
            if pictures and width in (375, 1320):
                page.screenshot(path=pictures / f"{scene}-{width}.png", full_page=scene == "auto")
        print(scene, "widths", *widths, flush=True)

    initial = [line for line, r in zip(data, fields) if "E1" in r[11].split(",")]
    assert len(initial) == 25
    rows(initial)
    assert "0 in supported" in read("#summary") and "23 with excessive widths" in read("#summary")
    assert "2 with host activity" in read("#summary")
    sizes("current", (320, 375, 480, 620, 768, 960, 961, 1050, 1141, 1320))
    click("#next")
    assert read("#rows") == "25–25 of 25" and page.is_disabled("#next")
    for k, chip, matched, different, active in [(6, "main", 533, 203, 83), (8, "C2", 610, 126, 16),
                                                (9, "E1", 711, 25, 0), (10, "D2", 604, 132, 16)]:
        click("#clear")
        click("#chip"+str(k))
        summary = read("#chip"+str(k))
        assert f"{matched} matched" in summary and f"{different} different" in summary, summary
        changed = [line for line, r in zip(data, fields) if chip in r[11].split(",")]
        assert len(changed) == different
        rows(changed)
        select("#effect", "Y")
        affected = [line for line in changed if line.split("\t")[12] == "Y"]
        assert len(affected) == active
        if active:
            rows(affected)
        else:
            assert page.locator("tbody tr").count() == 0 and page.is_disabled("#save")

    click("[data-jump=auto]")
    examples = [line for line, r in zip(data, fields) if r[2].endswith("irqwait-auto")]
    assert len(examples) == 2
    rows(examples)
    assert page.locator("td.focus.diff").all_inner_texts() == ["35000001", "35000100"]
    assert page.locator("td.board").all_inner_texts() == ["35000000"]*2
    assert page.locator(".badge").all_inner_texts() == ["Unattended"]*2
    assert "53 matched" in read("#chip8") and "72 matched" in read("#chip9")
    sizes("auto", (320, 375, 631, 962, 1280, 1320))
    click("[data-jump=width]")
    excess = [line for line, r in zip(data, fields) if r[1] == "D3Y" and r[3] != r[5]]
    excess = [line for line in excess if "\tside-" in line]
    assert len(excess) == 20
    rows(excess)
    assert read("#results").count("E1 · clip") == read("#results").count("Shift") == 20
    assert page.locator("td.focus.diff").count() == 20
    sizes("width", (375, 960, 1142, 1320))
    click("#clear")
    select("#result", "all")
    for name, subset in [("all", data), ("pair", old[:623]), ("attached", attached),
                         ("follow", data[-92:]), ("printed", [v for v in data if v.endswith("\tprintout")]),
                         ("observed", [v for v in data if not v.endswith("\tinferred")]),
                         ("inferred", [v for v in data if v.endswith("\tinferred")])]:
        select("#source", name)
        assert read("#source option:checked").startswith(str(len(subset))+" ·")
        rows(subset)
    click("[data-jump=mov]")
    assert page.locator("tbody tr").count() == 3
    click("[data-jump=D3T]")
    assert page.locator("td.focus.diff").count() == 16 and "Offset +1 clock" in read("#results")
    assert not errors, errors
    print("D3Y, widths, original and combined files, effect filters, offline exports passed")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, default=Path(__file__).resolve().parents[1]/"measured/pico.html")
    parser.add_argument("--chromium")
    parser.add_argument("--pictures", type=Path)
    args = parser.parse_args()
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium, timeout=180_000)
        try:
            check(browser.new_page(accept_downloads=True, offline=True), args.html, args.pictures)
        finally:
            browser.close()
