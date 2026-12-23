# SPDX-License-Identifier: Apache-2.0
"""Read every pixel bin after switching from the first to the resized route."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path

from playwright.sync_api import sync_playwright
import metal3


def check(page,markup):
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:errors.append(r.url))
    page.set_content(markup)
    page.set_default_timeout(60000)
    first=metal3.records()
    later=metal3.resized(first)
    assert later and markup==metal3.render(first)
    maps=page.locator("#maps select")
    note=page.locator("#repair-note")
    assert not note.is_visible()
    initial=[s.input_value() for s in maps.all()]
    for j,row in enumerate(later):
        original=next(r for r in first if r["id"]+"-resized"==row["id"])
        page.locator("#repairs button").nth(j).click()
        assert [s.input_value() for s in maps.all()]==[original["id"],row["id"]]
        assert note.is_visible()
        before,after=[b64decode(d["excess"]) for d in (original,row)]
        expected=[sum(x>=t for t in (1,2,4,6,8,12)) for x in after]
        observed=page.locator("#maps canvas").last.evaluate("""canvas=>{
           const w=canvas.width,h=canvas.height;
           const p=canvas.getContext("2d").getImageData(0,0,w,h).data;
           const colours=[0x0c192c,0x143e62,0x256c90,0x369f9c,0x98cc7b,0xfac452,0xfff1bf];
           return Array.from({length:239*98},(_,k)=>{
             const x=Math.floor((k%239+.5)*7200*w/1724160);
             const y=h-1-Math.floor((Math.floor(k/239)+.5)*7200*h/710640);
             const q=4*(y*w+x);
             return colours.indexOf((p[q]<<16)+(p[q+1]<<8)+p[q+2]);
           });
        }""")
        assert observed==expected
        for n in (1,8,10,max(before),max(after)):
            page.locator("#cut").evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'))}",n)
            common=sum(x>=n and y>=n for x,y in zip(before,after,strict=True))
            expect=f'{common:,} '+("cell" if common==1 else "cells")+f" at {n}+ in both maps"
            assert page.inner_text("#common")==expect
            assert page.locator("figcaption span").all_inner_texts()==[
                f"{sum(x>=n for x in v):,} cells at {n}+" for v in (before,after)]
        page.set_viewport_size({"width":360,"height":800})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        maps.first.select_option(row["id"])
        assert maps.last.input_value()==original["id"]
        page.click("#reset")
        assert not note.is_visible()
        assert [s.input_value() for s in maps.all()]==initial
        print(row["id"],len(observed),"cells, thresholds, overlap, swap and reset passed")
    assert not errors,errors


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("page",type=Path)
    p.add_argument("--chromium")
    a=p.parse_args()
    with sync_playwright() as api:
        b=api.chromium.launch(executable_path=a.chromium)
        try:
            check(b.new_page(offline=True),a.page.read_text())
        finally:
            b.close()
