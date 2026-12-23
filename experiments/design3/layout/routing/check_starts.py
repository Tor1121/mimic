# SPDX-License-Identifier: Apache-2.0
"""Exercise every profile comparison in the offline routing map."""
from argparse import ArgumentParser
from pathlib import Path
from playwright.sync_api import sync_playwright
import metal3


def review(page, html):
    issues = []
    page.on("pageerror", lambda e: issues.append(str(e)))
    page.on("request", lambda r: issues.append(r.url))
    page.set_default_timeout(30000)
    page.set_content(html)
    assert not issues, issues
    data = metal3.placement_profiles()
    base = data.pop("place-base")
    xs = metal3.projections()[0]["x"]
    graph = page.locator("#start-profile")
    for width in (1280, 390):
        page.set_viewport_size({"width": width, "height": 940})
        for trial, stages in data.items():
            button = page.locator(f'#start-buttons button[value="{trial}"]')
            button.click()
            assert button.get_attribute("aria-pressed") == "true"
            assert page.inner_text("#alt-name") == button.inner_text()
            for phase, a in base.items():
                which = page.locator(f'#milestones button[value="{phase}"]')
                assert which.is_enabled() == (phase in stages)
                if phase not in stages:
                    continue
                which.click()
                assert which.get_attribute("aria-pressed") == "true"
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                b = stages[phase]
                stats = page.inner_text("#start-stats")
                for key in ("peak", "over", "excess"):
                    assert f"{a[key]:,} → {b[key]:,}" in stats
                for ident, row in (("old", a), ("new", b)):
                    path = "M" + "L".join(f"{x} {1800-y}" for x, y in zip(xs, row["nets"]))
                    assert page.get_attribute(f"#{ident}-path", "d") == path
                got = graph.evaluate("""(svg,xs)=>{
                    const p=svg.getBoundingClientRect();
                    return xs.map(x=>{
                        const e=new PointerEvent('pointermove',{clientX:p.left+x*p.width/1724160});
                        svg.dispatchEvent(e);
                        return svg.getAttribute('aria-valuetext');
                    });
                }""", xs)
                expect = [f"{x/1000:.1f} µm · {n:,} → {m:,} nets · {'+' if m>n else ''}{m-n:,}"
                          for x, n, m in zip(xs, a["nets"], b["nets"], strict=True)]
                assert got == expect
                for key, index in (("Home", 0), ("ArrowRight", 1), ("End", 237), ("ArrowLeft", 236)):
                    graph.press(key)
                    assert graph.get_attribute("aria-valuetext") == expect[index]
                    assert graph.get_attribute("aria-valuenow") == str(index+1)
                for ident, row in (("old", a), ("new", b)):
                    page.click(f"#{ident}-peak")
                    assert page.inner_text("#start-reading") == expect[row["nets"].index(row["peak"])]
    assert not issues, issues
    print(f'{sum(map(len,data.values()))} comparisons, 238 cuts each at 1280 and 390 px passed')


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use assertions")
    parser = ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    html = args.file.read_text()
    assert html == metal3.render(metal3.records())
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=args.chromium)
        review(browser.new_page(offline=True), html)
        browser.close()
