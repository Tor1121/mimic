# SPDX-License-Identifier: Apache-2.0
"""Check the clocks and both paired grids for every grouping control offline."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path

from playwright.sync_api import sync_playwright

import metal3


def review(page,html):
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:errors.append(r.url))
    page.set_default_timeout(60000)
    page.set_content(html)
    assert html==metal3.render(metal3.records())
    rows=metal3.combined_routes()
    data={r["id"]:r for r in metal3.fixed_routes()+rows}
    buttons=page.locator("#grouped button")
    maps=page.locator("#maps select")
    assert buttons.count()==len(rows)>0
    for width in (1280,360):
        page.set_viewport_size({"width":width,"height":900})
        for i,r in enumerate(rows):
            page.click("#reset")
            buttons.nth(i).click()
            assert maps.first.input_value()==r["pair"] and maps.last.input_value()==r["id"]
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert page.is_visible("#repair-note")==r["id"].endswith("-resized")
            note=page.inner_text("#placement-note")
            before=data[r["pair"]]
            for row in [before,r]:
                assert row["name"] in note and f'{row["total"]:,}' in note
                if "clock_nets" in row:
                    assert f'{row["affected"]} of {row["clock_nets"]}' in note
            a,b=[b64decode(row["excess"]) for row in (before,r)]
            assert len(a)==len(b)==239*98
            for cut in (1,2,3,8):
                page.eval_on_selector("#cut","(s,n)=>{s.value=n;s.dispatchEvent(new Event('input'))}",cut)
                count=sum(x>=cut and y>=cut for x,y in zip(a,b))
                assert page.inner_text("#common").startswith(f"{count:,} cell")
                for side,grid in enumerate((a,b)):
                    n=sum(v>=cut for v in grid)
                    assert page.locator("#maps figcaption span").nth(side).inner_text()==f"{n:,} cells at {cut}+"
    assert not errors,errors
    print(f"{len(rows)} grouped comparisons matched both maps at four thresholds and two widths")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--chromium")
    args=parser.parse_args()
    with sync_playwright() as api:
        browser=api.chromium.launch(executable_path=args.chromium)
        review(browser.new_page(offline=True),args.file.read_text())
        browser.close()
