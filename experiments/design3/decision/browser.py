# SPDX-License-Identifier: Apache-2.0
"""Check the offline table, every circuit filter and the byte-exact TSV export."""
from argparse import ArgumentParser
from pathlib import Path

from playwright.sync_api import sync_playwright
from board import render, LEDGER


def test(page, path, pictures):
    errors=[]
    page.on("pageerror",lambda msg:errors.append(str(msg)))
    page.on("console",lambda msg:errors.append(msg.text) if msg.type=="error" else None)
    page.on("request",lambda req:errors.append(req.url) if not req.url.startswith("blob:") else None)
    page.set_default_timeout(120_000)
    assert path.read_text()==render()
    page.set_content(path.read_text())
    click,read,select=page.click,page.inner_text,page.select_option
    def visible():
        return page.locator("tbody tr").count()
    def download():
        with page.expect_download() as event:
            click("#save")
        assert event.value.suggested_filename=="measurements.tsv"
        return event.value.path().read_bytes()
    def widths(case,*sizes):
        for w in sizes:
            page.set_viewport_size(dict(width=w,height=930))
            width=page.locator("body").evaluate("e=>e.scrollWidth")
            assert width<=w,(w,width)
            problems=page.evaluate("""() => Array.from(document.querySelectorAll("td, th, button, label"),
                el=>el.scrollWidth>el.clientWidth+1?el.outerHTML.slice(0,80):"").filter(Boolean)""")
            assert not problems,(w,problems[:3])
            if pictures and w in (375,1320):
                page.screenshot(path=pictures/f"{case}-{w}.png",full_page=True)
        print(case,visible(),"rows, widths",*sizes,flush=True)

    assert visible()==5 and "639" in read("#chip9")
    assert all(n in read("#results") for n in ("side7","small-6","small-7","sm0","sm1"))
    assert page.locator("td.focus.diff").count()==5
    widths("remaining",320,375,480,620,768,960,961,1050,1280,1320)
    ledger=LEDGER.read_bytes().splitlines(keepends=True)
    for chip,match,diff,active in [(6,480,164,70),(8,557,87,3),(9,639,5,0),(10,551,93,3)]:
        click("#chip"+str(chip))
        assert str(match)+" matched" in read("#chip"+str(chip))
        assert read("#rows").endswith(" of "+str(diff)),read("#rows")
        assert str(active)+" in supported" in read("#summary")
        assert len(download().splitlines())==diff+1
        select("#effect","Y")
        if active:
            assert len(download().splitlines())==active+1
        else:
            assert visible()==0 and page.is_disabled("#save")
        select("#effect","all")
    click("#clear")
    click('[data-jump=mov]')
    assert visible()==3 and page.locator("td.focus.diff").count()==3
    assert [x.decode().split("\t")[2] for x in download().splitlines()[1:]]==["mov","hold-mov","live-mov"]
    widths("mov",375,1320)
    click('[data-jump=D3T]')
    assert visible()==16 and page.locator("td.focus.diff").count()==16
    assert "Offset +1 clock" in read("#results") and "Offset +0 clocks" in read("#results")
    click('[data-jump=D3X]')
    assert read("#rows")=="1–24 of 62"
    click("#next")
    assert read("#rows")=="25–48 of 62"
    click("#next")
    assert read("#rows")=="49–62 of 62" and page.is_disabled("#next")
    click("#back")
    assert read("#rows")=="25–48 of 62"
    click("#clear")
    select("#source","attached")
    assert "618" in read("#chip9") and "536" in read("#chip8")
    select("#result","all")
    assert download()==b"".join(ledger[:624])
    select("#source","inferred")
    assert "Inferred equality" in read("#results")
    widths("inferred",320,645,962,1280)
    select("#source","all")
    assert download()==LEDGER.read_bytes()
    select("#source","printed")
    assert read("#rows")=="1–24 of 634"
    page.fill("#search","not-a-probe")
    assert page.is_visible("#empty") and visible()==0
    assert not errors,errors
    print("offline comparison, all profiles, disjoint subsets and exact raw export passed")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Use assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("--html",type=Path,default=Path(__file__).resolve().parents[1]/"measured"/"readings.html")
    p.add_argument("--chromium")
    p.add_argument("--pictures",type=Path)
    a=p.parse_args()
    if a.pictures:
        a.pictures.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as api:
        browser=api.chromium.launch(executable_path=a.chromium,timeout=180_000)
        try:
            test(browser.new_page(accept_downloads=True,offline=True),a.html,a.pictures)
        finally:
            browser.close()
