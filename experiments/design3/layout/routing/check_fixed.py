# SPDX-License-Identifier: Apache-2.0
"""Check that the layer buttons compare like placements and no data is fetched."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path

from playwright.sync_api import sync_playwright

import metal3


def check(page, html):
    errors = []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("request",lambda r: errors.append(r.url))
    page.set_default_timeout(60000)
    page.set_content(html)
    controls = metal3.records()
    assert html == metal3.render(controls)
    pairs = metal3.fixed_routes()
    originals = {r["id"]:r for r in controls+metal3.placed_routes()}
    selectors = page.locator("#maps select")
    buttons = page.locator("#fixed button")
    assert buttons.count()==len(pairs)>0
    for width in (1280,360):
        page.set_viewport_size({"width":width,"height":900})
        for index,r in enumerate(pairs):
            page.click("#reset")
            buttons.nth(index).click()
            assert selectors.first.input_value()==r["base"] and selectors.last.input_value()==r["id"]
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            note = page.locator("#placement-note").inner_text()
            assert f'{r["affected"]} of {r["clock_nets"]}' in note
            assert r["name"] in note and f'{r["total"]:,}' in note
            a = b64decode(originals[r["base"]]["excess"])
            b = b64decode(r["excess"])
            assert len(a)==len(b)==239*98
            for cut in (1,8):
                if cut==8:
                    page.click("#eight")
                shared = sum(x>=cut and y>=cut for x,y in zip(a,b,strict=True))
                assert page.locator("#common").inner_text().startswith(f"{shared:,} cell")
                for j,values in enumerate((a,b)):
                    count = sum(n>=cut for n in values)
                    assert page.locator("#maps figcaption span").nth(j).inner_text()==f"{count:,} cells at {cut}+"
            selectors.first.select_option(r["id"])
            assert selectors.last.input_value()==r["base"]
    assert not errors,errors
    print(len(pairs),"matched placements at both widths and both thresholds passed")


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium)
        check(browser.new_page(offline=True),args.file.read_text())
        browser.close()
