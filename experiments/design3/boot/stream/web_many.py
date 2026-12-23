# SPDX-License-Identifier: Apache-2.0
"""Choose fresh reports after each boundary in the actual offline page."""
import argparse
from gzip import decompress
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"bench"))
from browser import pcap  # noqa: E402


def exercise(page,html,reference,out):
    calls,errors = [],[]
    address = "https://bench.invalid/"
    page.route(address,lambda route:route.fulfill(content_type="text/html; charset=utf-8",body=html.read_bytes()))
    page.on("request",lambda req:calls.append(req.url) if not req.url.startswith("blob:") else None)
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.on("console",lambda msg:errors.append(msg.text) if msg.type=="error" else None)
    page.set_default_timeout(180_000)
    page.goto(address)
    def read(name):
        return json.loads((reference/(name+".json")).read_bytes())
    def data(key):
        with page.expect_download() as item:
            page.click("#"+key)
        return item.value.path().read_bytes()
    def wait(selector):
        page.locator(selector+", #error:not([hidden])").wait_for(state="attached",timeout=5_400_000)
        assert page.is_hidden("#error"),page.inner_text("#error")

    initial = read("run")
    rows = [initial,*read("continuation")["following"]]
    control = read("continuous")
    assert len(rows)==3
    page.select_option("#mode","faster")
    page.select_option("#ps","0")
    page.click("#example")
    assert page.inner_text("#period")=="−77 ppm" and page.inner_text("#cable")=="0 ns each way"
    assert "+93 ppm · 5 ns" in page.inner_text("#plan")
    assert page.locator("#polls button").count()==21
    assert page.is_hidden("#host") and page.is_disabled("#first") and page.is_hidden("#next")
    assert "Frame 27" in page.inner_text("#note") and "toggle changed" in page.inner_text("#note")
    page.click("#polls button:nth-child(12)")
    assert "Frame 28" in page.inner_text("#note") and "repeats" in page.inner_text("#note")
    archived = json.loads((HERE/"evidence/slower-5ns/continuous.json").read_bytes())
    shown = json.loads(data("packets"))
    assert shown["recorded"] and shown["hashes"]==archived["hashes"]
    assert [p["fcs"] for p in shown["result"]["frames"]]==[p["fcs"] for p in archived["send"]]
    pcap(data("frames"),shown["result"]["frames"])
    page.click("#example")
    assert page.locator("#polls button").count()==7
    print("Both recorded examples, settings, repeated bytes and PCAP pass",flush=True)
    page.select_option("#mode","slower" if initial["offset"]>0 else "faster")
    page.select_option("#ps",str(initial["delay_ps"]))
    page.click("#start")
    wait("#first:enabled")
    print("Verified initial SPI programming",flush=True)
    fault = False
    for i,row in enumerate(rows):
        if i:
            page.click("#next")
            assert page.input_value("#first").lower().replace(" ","")==rows[i-1]["reports"][1]
            assert page.is_enabled("#second") and page.is_disabled("#mode")
            assert page.is_disabled("#fault")==fault
        if not fault:
            page.set_checked("#fault",row["lost_ack"])
        else:
            assert not row["lost_ack"] and not page.is_checked("#fault")
        fault |= row["lost_ack"]
        for name,report in zip(("first","second"),row["reports"],strict=True):
            page.fill("#"+name,report)
        page.click("#send button[type=submit]")
        count = 2*(i+1)
        # The opening example already contains two rows. Require the live
        # badge and the row count from the new group together.
        wait(f".readout:has(#badge.live) #body tr:nth-child({count})")
        assert page.is_hidden("#example")
        assert page.locator("#polls button").count()==7*(i+1)
        assert page.locator("#body tr").count()==count
        assert page.locator("#scopeButtons button").count()==count
        assert page.is_visible("#next")==(i<2)
        assert page.is_disabled("#first")
        page.click(f"#polls button:nth-child({7*i+4})")
        if i:
            assert "toggle changed" in page.inner_text("#note")
        page.click(f"#polls button:nth-child({7*i+5})")
        assert ("repeats" in page.inner_text("#note"))==row["lost_ack"]
        for n in (count-2,count-1):
            page.click(f"#scopeButtons button:nth-child({n+1})")
            assert int(page.inner_text("#oe"))==control["send"][n]["overlap"]
            assert int(page.inner_text("#active"))==control["send"][n]["visible"]
        log = json.loads(data("packets"))
        assert not log["recorded"] and log["loss"]==fault
        assert log["reports"]==[item for r in rows[:i+1] for item in r["reports"]]
        assert len(log["result"]["packets"])==62+23*(i+1)+int(fault)
        pcap(data("frames"),log["result"]["frames"])
        print("Group",i+1,"complete",log["reports"],flush=True)

    assert log["hashes"]==control["hashes"]
    for side in ("host","device"):
        full = b"".join(decompress((reference/(prefix+side+".gz")).read_bytes()) for prefix in ("","extra-"))
        assert decompress(data(side))==full
    for width in (1280,800,390,320):
        page.set_viewport_size(dict(width=width,height=988))
        page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=out/(str(width)+".png"),full_page=True)
    page.click("#reset")
    assert page.is_visible("#start") and page.is_hidden("#host") and page.is_disabled("#first")
    assert calls==[address] and not errors,(calls,errors)
    print("Verified both full traces and every packet download offline",flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path)
    p.add_argument("reference",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--chromium",default="/usr/bin/chromium")
    a = p.parse_args()
    assert __debug__
    a.out.mkdir()
    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=a.chromium)
        session = browser.new_context(offline=True,accept_downloads=True)
        try:
            exercise(session.new_page(),a.html,a.reference,a.out)
        finally:
            session.close()
            browser.close()
