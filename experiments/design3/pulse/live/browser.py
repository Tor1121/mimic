# SPDX-License-Identifier: Apache-2.0
"""Verify the offline page, including its files and both fresh package programs."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
TX = HERE.parent/"tx/evidence"


def read(path):
    return json.loads(path.read_bytes())


def check(context, html, dest, which):
    requests, errors = [], []
    page = context.new_page()
    address = "https://link.invalid/"
    page.route(address,lambda r:r.fulfill(content_type="text/html; charset=utf-8",body=html.read_bytes()))
    page.on("request",lambda req:requests.append(req.url) if not req.url.startswith("blob:") else None)
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
    page.set_default_timeout(180000)
    page.goto(address)

    def wait(selector):
        page.locator(selector+", #error:not([hidden])").wait_for(state="attached",timeout=3600000)
        assert page.is_hidden("#error"),page.inner_text("#error")

    def download(selector):
        with page.expect_download(timeout=180000) as f:
            page.click("#"+selector)
        assert f.value.suggested_filename.startswith("mimic-")
        return f.value.path().read_bytes()

    def snap(key,width):
        page.set_viewport_size(dict(width=width,height=920))
        page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))")
        assert page.evaluate("document.documentElement.scrollWidth")<=width
        assert page.locator("#graph text").count()>=15
        assert page.locator("#received strong").count()==8
        page.screenshot(path=dest/f"{key}-{width}.png",full_page=True)

    def files(mode,slot,live):
        reference = TX/mode
        recorded = read(reference/"receipt.json")
        cmd = json.loads(decompress((reference/"plan.json.gz").read_bytes()))
        frame = recorded["frames"][slot]
        data = json.loads(download("saveJson"))
        wave = download("saveWave")
        start = (recorded["first_input"]+slot*432000)*5
        raw = decompress((reference/"pins.gz").read_bytes())[start:start+5*432000]
        assert wave==raw[2::5].translate(bytes((x>>5)&1 for x in range(256)))
        assert data["pulse"]==sha256(wave).hexdigest()
        assert data["recorded"]!=live and data["source"]==cmd["frames"][slot]
        assert data["fifo"]["body"]==frame["body"]
        assert data["fifo"]["channels"]==frame["channels"]
        assert data["fifo"]["accepted"]==frame["valid"]
        assert data["fifo"]["crc"]==int(frame["check"],16)
        assert data["fifo"]["residue"]==(int(frame["check"],16)^int(frame["calculated"],16))
        assert data["wire"]["inserted"]==frame["inserted"]
        assert len(data["wire"]["marks"])==frame["pulses"]
        assert data["wire"]["end"]==frame["end"]
        assert len(data["service"])==len(data["replies"])==19
        assert "raw" not in data
        return data

    assert page.inner_text("#modelOut")=="62"
    assert page.inner_text("#decision")=="Accepted"
    assert page.inner_text("#crc")=="BDDF" and page.inner_text("#residue")=="0000"
    assert "3F" in page.inner_text("#alignment") and "7E" in page.inner_text("#alignment")
    assert "Stuffed zero" in page.inner_text("#kind") and page.input_value("#index")=="153"
    assert page.is_disabled("#ch1")
    if which=="record":
        for width in (1280,820,390,320):
            snap("recorded",width)
        page.click("#first")
        assert page.input_value("#index")=="0" and page.is_disabled("#previous")
        page.click("#payload")
        assert "Channel data" in page.inner_text("#kind")
        page.click("#end")
        page.click("#next")
        assert "Closing flag" in page.inner_text("#kind")
        page.click("#previous")
        assert "Stuffed zero" in page.inner_text("#kind")
        page.locator("#graph .hit").last.click()
        assert page.is_disabled("#next")
        page.locator("details summary").click()
        for mode in ("clean","changed"):
            page.click("#correct" if mode=="clean" else "#change")
            for i,model in enumerate((55,22,62)):
                page.click(f'[data-model="{model}"]')
                assert page.inner_text("#modelOut")==str(model if mode=="clean" else 254)
                assert page.inner_text("#decision")==("Accepted" if mode=="clean" else "Rejected")
                files(mode,i,False)
        snap("altered",390)
        print("All six examples, pulse markers, four widths and twelve files pass",flush=True)
    else:
        page.set_viewport_size(dict(width=390 if which=="changed" else 1280,height=925))
        if which=="changed":
            page.click("#change")
        page.click("#boot")
        wait("#model:enabled")
        assert page.is_disabled("#change") and page.is_enabled("#ch8")
        print("Verified SPI boot",which,flush=True)
        page.click("#run")
        wait("#run:enabled")
        first = files(which,2,True)
        assert first["index"]==1
        snap(which,390 if which=="changed" else 1280)
        print(which,first["pulse"],first["fifo"]["irq"],flush=True)
        if which=="clean":
            page.fill("#model","1")
            for i,v in enumerate([1,2,511,512,1023,1024,2045,2046],1):
                page.fill(f"#ch{i}",str(v))
                assert page.input_value(f"#slider{i}")==str(v)
            page.click("#run")
            wait("#run:enabled")
            second = files("series",0,True)
            assert second["index"]==2 and page.inner_text("#modelOut")=="1"
            snap("new",390)
            print("Fresh channel extremes matched in slot two",second["pulse"],flush=True)
            page.click("#center")
            assert all(page.input_value(f"#ch{i}")=="1024" for i in range(1,9))
        page.click("#reset")
        assert page.is_visible("#boot") and page.is_enabled("#change") and page.is_disabled("#ch8")
    assert requests==[address],requests
    assert not errors,errors


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("which",choices=["record","clean","changed"])
    p.add_argument("--chromium",default="/usr/bin/chromium")
    args=p.parse_args()
    assert __debug__
    args.out.mkdir()
    with sync_playwright() as tool:
        browser=tool.chromium.launch(executable_path=args.chromium)
        context=browser.new_context(offline=True,accept_downloads=True)
        check(context,args.html,args.out,args.which)
        browser.close()
