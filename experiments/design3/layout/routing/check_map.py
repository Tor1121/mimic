# SPDX-License-Identifier: Apache-2.0
"""Exercise both maps and verify every displayed cell in an offline browser."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path

from playwright.sync_api import sync_playwright
import metal3


def check_maps(page, html, rows, folder):
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:errors.append(r.url))
    page.set_content(html)
    page.set_default_timeout(60000)
    assert page.locator("tbody tr").count()==len(rows)
    options=page.locator("select")
    for i,r in enumerate(rows):
        options.first.select_option(r["id"])
        assert options.first.input_value()!=options.last.input_value()
        expected=b64decode(r["excess"])
        # Read all colour bins from the canvas, including the larger final row and column.
        got=page.locator("canvas").first.evaluate("""canvas=>{
            const cx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
            const bytes=cx.getImageData(0,0,w,h).data;
            return Array.from({length:239*98},(_,n)=>{
             const x=Math.floor((n%239+.5)*7200*w/1724160);
             const y=h-1-Math.floor((Math.floor(n/239)+.5)*7200*h/710640);
             const offset=(y*w+x)*4;
             return bytes[offset]*65536+bytes[offset+1]*256+bytes[offset+2]});
            }""")
        palette=[0x0c192c,0x143e62,0x256c90,0x369f9c,0x98cc7b,0xfac452,0xfff1bf]
        assert got==[palette[sum(n>=v for v in (1,2,4,6,8,12))] for n in expected]
        page.click("#eight")
        assert page.locator("figcaption span").first.inner_text()==f'{r["eight"]:,} cells at 8+'
        page.click("#reset")
    for w,h in ((1280,930),(390,900)):
        page.set_viewport_size({"width":w,"height":h})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=folder/f"width-{w}.png",full_page=True)
        canvas=page.locator("canvas").first
        canvas.click(position=dict(x=1,y=1))
        assert " ".join(page.inner_text("#location").split())=="x 0.00–7.20 µm · y 698.40–710.64 µm"
        canvas.press("ArrowRight")
        canvas.press("ArrowDown")
        assert "x 7.20–14.40" in page.inner_text("#location")
        page.click("#eight")
        other=rows[-1] if rows[-1]["id"]=="original" else rows[1]
        assert page.locator("figcaption span").all_inner_texts()==[
            f'{row["eight"]:,} cells at 8+' for row in (rows[0],other)]
        page.click("#reset")
    assert not errors, errors


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Use assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("page",type=Path)
    p.add_argument("pictures",type=Path)
    p.add_argument("--chromium")
    a=p.parse_args()
    a.pictures.mkdir()
    records=metal3.records()
    markup=a.page.read_text()
    assert markup==metal3.render(records)
    with sync_playwright() as api:
        browser=api.chromium.launch(executable_path=a.chromium)
        try:
            check_maps(browser.new_page(offline=True),markup,records,a.pictures)
        finally:
            browser.close()
    print(len(records),"maps, all colour bins, 8+ filter, keyboard and mobile widths passed")
