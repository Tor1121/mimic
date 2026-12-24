# SPDX-License-Identifier: Apache-2.0
"""Validate all changed-start maps against the actual global routing grids."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path
from playwright.sync_api import sync_playwright
import metal3


def check(page, html):
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("request", lambda r: problems.append(r.url))
    page.set_content(html)
    page.set_default_timeout(60000)
    original = metal3.records()
    assert html == metal3.render(original)
    maps = page.locator("#maps select")
    buttons = page.locator("#alternatives button")
    trials = metal3.placed_routes()
    assert len(trials) == buttons.count() > 0
    note = page.locator("#placement-note")
    for width in (1280,360):
        page.set_viewport_size({"width": width, "height": 900})
        for j,row in enumerate(trials):
            buttons.nth(j).click()
            assert note.is_visible() and row["name"] in note.inner_text()
            for key in ("seconds", "total", "m1", "eight"):
                assert f"{int(row[key]):,}" in note.inner_text()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert maps.first.input_value() == "ndr-none" and maps.last.input_value() == row["id"]
            grid = b64decode(row["excess"])
            assert len(grid) == 23422
            actual = page.locator("#maps canvas").last.evaluate("""canvas=>{
                const w=canvas.width,h=canvas.height;
                const d=canvas.getContext('2d').getImageData(0,0,w,h).data;
                const levels=[0x0c192c,0x143e62,0x256c90,0x369f9c,0x98cc7b,0xfac452,0xfff1bf];
                return Array.from({length:239*98},(_,i)=>{
                    const x=Math.floor((i%239+.5)*7200*w/1724160);
                    const y=h-1-Math.floor((Math.floor(i/239)+.5)*7200*h/710640);
                    const k=4*(y*w+x);
                    return levels.indexOf(d[k]*65536+d[k+1]*256+d[k+2]);
                });
            }""")
            assert actual == [sum(x>=n for n in (1,2,4,6,8,12)) for x in grid]
            page.click("#eight")
            assert f'{row["eight"]:,} cells at 8+' in page.locator("#maps figcaption span").last.inner_text()
            maps.first.select_option(row["id"])
            assert maps.last.input_value() == "ndr-none" and note.is_visible()
            page.click("#reset")
            assert not note.is_visible()
    assert not problems, problems
    print(len(trials), "placement trials, each 23,422 cells at two widths passed")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium)
        check(browser.new_page(offline=True), args.file.read_text())
        browser.close()
