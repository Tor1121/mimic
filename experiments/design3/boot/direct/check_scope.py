# SPDX-License-Identifier: Apache-2.0
"""Open the view offline and recover the pins from every plotted step."""
from argparse import ArgumentParser
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent


def check(browser, html, data, pictures):
    page = browser.new_page(offline=True)
    page.set_default_timeout(120_000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda req: errors.append(req.url))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.set_content(html)
    click, read = page.click, page.inner_text
    assert not errors, errors
    assert page.title() == "The last clock for a USB report"
    assert read("#clock") == "1,248,468"
    assert page.evaluate("""() => {
        const rows = Array.from(document.querySelectorAll('.row'));
        return rows.length === 6 && rows.every(row => {
            const color = selector => getComputedStyle(row.querySelector(selector)).stroke;
            return color('path:not([class])') !== color('.grid') &&
                   color('.grid') === getComputedStyle(document.querySelector('.grid')).stroke;
        });
    }"""), "A grid line looks like a pin transition"
    for width in (1240, 760, 736, 680, 393, 320):
        page.set_viewport_size({"width": width, "height": 900})
        for control in ("#before", "#after", "#slow"):
            click(control)
            assert page.evaluate("""() => {
                const d=document.documentElement;
                return d.scrollWidth===d.clientWidth &&
                    Array.from(document.querySelectorAll('button,select,main,figure,.box,figcaption,aside'))
                    .every(n=>n.scrollWidth<=n.clientWidth+1);
            }"""), (width, control)
            if pictures and (width, control) in ((1240, "#before"), (393, "#slow"), (320, "#after")):
                page.screenshot(path=str(pictures/f"{width}.png"), full_page=True)
    print("Six viewport widths passed")
    page.set_viewport_size({"width": 995, "height": 870})
    click("#before")
    click("#next")
    assert read("#reply") == "NAK" and page.is_hidden("#bytes") and not read("#frame")
    click("#prev")
    assert read("#reply") == "DATA0 → ACK"
    click("summary")
    assert len(page.locator("mark").all_text_contents()) == 2
    click("#slow")
    assert "12 clocks" in read("#explain")
    assert "2 extra clocks" in read("#explain")
    page.focus("#slide")
    for key, at in (("Home", 0), ("ArrowRight", 1), ("End", 64), ("ArrowLeft", 63)):
        page.keyboard.press(key)
        assert read("#clock") == f"{data['base']+at:,}"
        assert page.is_disabled("#prev") == (at == 0) and page.is_disabled("#next") == (at == 64)

    # Derive the displayed bits from path geometry. Don't consult the JS model.
    for key, group in data["samples"].items():
        page.select_option("#payload", key)
        rows = page.evaluate(r"""() => {
            const $=s=>document.querySelector(s);
            const extract=where=>Array.from(document.querySelectorAll(where+' svg path:not([class])'),node=>{
                const bits=Array.from(node.getAttribute("d").matchAll(/V(\d+)H(\d+)/g));
                if(bits.length!==100 || bits.some(([,y,x],k)=>+x!==(k+1)*10 || !['6','25'].includes(y)))
                    throw Error('invalid trace');
                return bits.map(([,y])=>y==='6'?1:0).join('');
            });
            return Array.from({length:65},(_,i)=>{
                $('#slide').value=i;
                $('#slide').dispatchEvent(new Event('input'));
                return {
                    clock:$('#clock').textContent, answer:$('#reply').textContent,
                    numbered:$('#first').textContent, lookup:$('#lookup').textContent,
                    frame:$('#frame').textContent, shown:!$('#bytes').hidden,
                    first:extract('#decision'), second:extract('#handoff')
                };
            });
        }""")
        for i, row in enumerate(rows):
            lag = data["turns"][i]
            expected = group["traces"][str(lag)]
            assert row["clock"] == f"{data['base']+i:,}"
            assert row["shown"] == (lag == 0)
            assert row["answer"] == ("NAK" if lag else "DATA0 → ACK")
            assert row["frame"] == ("" if lag else group["frame"])
            assert f"{expected['reply']:,}" in row["numbered"]
            _, _, a, b, c, _ = data["sm"][i]
            assert row["lookup"].endswith(f"request +{a} / SRAM +{b} / FIFO reply +{c}")
            for field, masks in (("first", (8, 4)), ("second", (8, 4, 1, 2))):
                assert row[field] == ["".join(str(int(bool(int(x, 16)&m))) for x in expected[field])
                                      for m in masks], (key, i)
        print(group["report"], len(rows), "choices and 39,000 plotted levels checked")
    assert not errors, errors
    print("Offline controls, frame bytes and keyboard passed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--pictures", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--cache", type=Path, help="use a prior scope.collect() result during development")
    args = parser.parse_args()
    assert __debug__
    if args.pictures:
        args.pictures.mkdir()
    if args.cache:
        source = json.loads(args.cache.read_bytes())
    else:
        from scope import collect
        source = collect()
    page_text = (ROOT/"scope.html").read_text()
    template = (ROOT/"scope.html.in").read_text()
    assert page_text == template.replace("@RECORD@", json.dumps(source, separators=(",", ":")))
    with sync_playwright() as api:
        engine = api.chromium.launch(executable_path=args.chromium, timeout=180_000)
        try:
            check(engine, page_text, source, args.pictures)
        finally:
            engine.close()
