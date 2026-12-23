# SPDX-License-Identifier: Apache-2.0
"""Check every displayed vertical cut, the track estimates and mouse and key inputs."""
from argparse import ArgumentParser
from pathlib import Path
from playwright.sync_api import sync_playwright
import metal3


def review(page,html):
    problems=[]
    page.on("pageerror",lambda e:problems.append(str(e)))
    page.on("request",lambda r:problems.append(r.url))
    page.set_content(html)
    page.set_default_timeout(60000)
    graph = page.locator("#profile")
    for width in (1280,390):
        page.set_viewport_size({"width":width,"height":940})
        for i,s in enumerate(metal3.projections()):
            page.click("#after" if i else "#before")
            assert f'{s["peak"]:,} nets' in page.inner_text("#section-reading")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            got = page.evaluate("""()=>{
                const svg=document.getElementById('profile'),p=svg.getBoundingClientRect();
                return Array.from({length:238},(_,i)=>{
                    const e=new PointerEvent('pointermove',{clientX:p.left+7200*(i+1)*p.width/1724160});
                    svg.dispatchEvent(e);
                    return svg.getAttribute('aria-valuetext');
                });
            }""")
            expect=[f"{x/1000:.1f} µm · {v:,} nets · {a:,} signals and {b:,} clocks"
                    for x,v,a,b in zip(s["x"],s["total"],s["signals"],s["clocks"])]
            assert got==expect
            for j,r in enumerate(s["ideal"]):
                button=page.locator("#budget button").nth(j)
                button.click()
                assert button.get_attribute("aria-pressed")=="true"
                stats = page.inner_text("#cut-stats")
                assert f'{r["tracks"]:,} tracks' in stats and f'{r["cuts_over"]} of 238' in stats
                assert int(page.get_attribute("#above","height"))==1800-r["tracks"]
            for key,index in (("Home",0),("ArrowRight",1),("End",237),("ArrowLeft",236)):
                graph.press(key)
                assert graph.get_attribute("aria-valuetext")==expect[index]
            page.click("#peak")
            assert graph.get_attribute("aria-valuetext")==expect[s["total"].index(s["peak"])]
    assert not problems, problems


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Use assertions")
    p=ArgumentParser()
    p.add_argument("file",type=Path)
    p.add_argument("--chromium")
    args=p.parse_args()
    html=args.file.read_text()
    assert html==metal3.render(metal3.records())
    with sync_playwright() as api:
        browser=api.chromium.launch(executable_path=args.chromium)
        review(browser.new_page(offline=True),html)
        browser.close()
    print("Both stages, 238 cuts and six budgets passed at both widths")
