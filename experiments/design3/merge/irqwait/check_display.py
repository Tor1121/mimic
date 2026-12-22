# SPDX-License-Identifier: Apache-2.0
"""Test an offline copy, its 192 clock selections and every exported row."""
import argparse
import csv
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from display import render
from scope import CASES, COLUMNS


def check_page(page, traces, html, images):
    page.set_default_timeout(120_000)
    captured = []
    page.on("pageerror", lambda err: captured.append(str(err)))
    page.on("request", lambda req: captured.append(req.url) if not req.url.startswith("blob:") else None)
    page.on("console", lambda msg: captured.append(msg.text) if msg.type == "error" else None)
    page.set_content(html)
    read, click = page.inner_text, page.click
    assert read("#tick") == "Tick 5" and read("#source") == "D3Y 012"
    for width in (1280, 840, 650, 426, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        page.evaluate("window.dispatchEvent(new Event('resize'))")
        assert page.evaluate("document.documentElement.scrollWidth") == width
        assert page.evaluate("""() => [...document.querySelectorAll('.lane, .switch, .bar, .source li')]
            .every(e=>e.scrollWidth<=e.clientWidth+1)"""), width
        if images and width in (1280, 390):
            page.screenshot(path=images/f"width{width}.png", full_page=True)
        click('.lane button[aria-label="Tick 2"]')
        assert read("#tick") == "Tick 2"
        click("#clash")
    page.set_viewport_size({"width": 1190, "height": 820})
    for name, rec in traces["cases"].items():
        plane, op, _ = name.split("-")
        click(f"[data-plane={plane}]")
        click(f"[data-op={op}]")
        assert read("#tick") == "Tick 5" and read("#source") == f'D3Y {rec["sample"]:03d}'
        assert page.locator("#program small").all_inner_texts() == rec["words"]
        actual = page.locator("#results td").all_inner_texts()
        assert actual[0] == actual[-1] == rec["pico"] and actual[1:4] == [actual[1]]*3
        assert (actual[1] != actual[-1]) == (op == "irqwait")
        field = "enable" if plane == "dirs" else "level"
        expected = []
        for i in range(32):
            def values(case, cols):
                return ["·" if case[key][i] is None else str(case[key][i]) for key in cols]
            expected.append(["", str(rec["main"]["irq"][i] >> 4),
                             *values(rec["main"], ("pc0", "sm0", "pc1", "sm1", field)),
                             *values(rec["enabled"], ("pc1", "sm1", field))])
        actual = page.evaluate("""() => Array.from({length:32},(_,i)=>{
          let r=document.getElementById('range');
          r.value=i; r.dispatchEvent(new Event('input'));
          return Array.from(document.querySelectorAll('.track>b'),b=>b.textContent)})""")
        assert actual == expected, name
        with page.expect_download() as job:
            click("#export")
        dl = job.value
        assert dl.suggested_filename == f"{plane}-{op}-rtl.csv"
        with dl.path().open() as src:
            rows = list(csv.reader(src))
        expected = []
        for case in CASES:
            label = {"enabled": "e1-on", "e1": "e1-off"}.get(case, case)
            for i in range(32):
                expected.append([label, str(i)] + ["" if rec[case][key][i] is None else
                                                     str(rec[case][key][i]) for key in COLUMNS])
        assert rows[1:] == expected
        print(name, "32 selected ticks and", len(expected), "exported rows")
    page.keyboard.press("Home")
    assert read("#tick") == "Tick 0" and page.is_disabled("#prev")
    page.keyboard.press("ArrowRight")
    assert read("#tick") == "Tick 1"
    page.keyboard.press("End")
    assert read("#tick") == "Tick 31" and page.is_disabled("#next")
    click("#play")
    page.wait_for_function("document.getElementById('range').value >= 1")
    click("#play")
    assert "Pause" not in read("#play")
    assert not captured, captured
    print("Six screen widths, controls, offline operation and CSV passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("traces", type=Path)
    p.add_argument("html", type=Path)
    p.add_argument("--pictures", type=Path)
    p.add_argument("--chromium")
    args = p.parse_args()
    if args.pictures:
        args.pictures.mkdir()
    traces = json.loads(args.traces.read_bytes())
    text = args.html.read_text()
    assert text == render(traces)
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium, timeout=180_000)
        try:
            check_page(browser.new_page(offline=True, accept_downloads=True), traces, text, args.pictures)
        finally:
            browser.close()
