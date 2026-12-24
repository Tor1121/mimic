# SPDX-License-Identifier: Apache-2.0
"""Exercise the offline file, including the cold-start worker and all downloads."""
import argparse
from binascii import crc32
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
from time import monotonic

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SAVED = HERE.parent/"clocks/evidence"


def pcap(data, results):
    assert unpack_from("<IHHIIII",data)==(0xa1b23c4d,2,4,0,0,65535,1)
    pos = 24
    for f in results:
        s,t,a,b = unpack_from("<4I",data,pos)
        pos += 16
        assert s==0 and t==round(f["start"]*1000/48) and a==b==68
        body = data[pos:pos+a]
        assert len(body)==a and body.hex()==f["hex"][:-8]
        assert crc32(body).to_bytes(4,"little").hex()==f["fcs"]
        assert body[52:56]+body[60:64]==bytes.fromhex(f["report"])
        pos += a
    assert pos==len(data)


def inspect_page(page, folder, live):
    manifest = json.loads((folder/"run.json").read_bytes())
    timing = json.loads((folder/"timing.json").read_bytes())

    def download(key):
        with page.expect_download() as item:
            page.click("#"+key)
        result = item.value
        assert result.suggested_filename.startswith("mimic-"+("live" if live else "example")+"-")
        return result.path().read_bytes()

    value = json.loads(download("packets"))
    assert value["recorded"] is not live
    assert value["reports"]==manifest["reports"] and value["loss"]==manifest["lost_ack"]
    assert value["ps"]==manifest.get("delay_ps",0) and len(value["result"]["packets"])==timing["packets"]
    assert value["mode"]==("slower" if manifest["offset"]>0 else "faster")
    frames = value["result"]["frames"]
    assert [f["report"] for f in frames]==manifest["reports"]
    assert [f["fcs"] for f in frames]==[f["fcs"] for f in timing["send"]]
    assert [f["raw"] for f in value["result"]["inputs"]]==[r["raw"] for r in timing["receive"]]
    pcap(download("frames"),frames)
    for name in ("host","device"):
        assert value["hashes"][name]==manifest[name]
        if live:
            raw = decompress(download(name))
            assert sha256(raw).hexdigest()==manifest[name]
            assert raw==decompress((folder/(name+".gz")).read_bytes())
    for i, label in enumerate(("a","b")):
        page.click("#"+label)
        assert int(page.inner_text("#oe"))==timing["send"][i]["overlap"]
        assert int(page.inner_text("#active"))==timing["send"][i]["visible"]
        page.focus("#cursor")
        page.keyboard.press("Home")
        assert "USB idle" in page.inner_text("#reading")
        page.keyboard.press("End")
        assert "ETH idle" not in page.inner_text("#reading")
    page.click("#polls button:nth-child(5)")
    assert ("repeats" in page.inner_text("#note"))==value["loss"]
    page.click("#list summary")
    assert page.locator("#log tr").count()==timing["packets"]
    page.click("#list summary")
    page.click("#polls button:nth-child(4)")
    return value["hashes"]


def exercise(page, html, out, folder, width):
    errors = []
    # An in-memory secure origin gives the worker Web Crypto on runners that
    # disallow file: navigation. The whole browser context stays offline.
    address = "https://bench.invalid/"
    page.route(address,lambda route: route.fulfill(content_type="text/html; charset=utf-8",body=html.read_bytes()))
    def network(req):
        if req.url!=address and not req.url.startswith("blob:"):
            errors.append("Request "+req.url[:90])

    page.on("request",network)
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("console",lambda e: errors.append(e.text) if e.type=="error" else None)
    page.set_default_timeout(150_000)
    page.goto(address)
    assert not errors, errors
    click = page.click
    def picture(name,w):
        page.set_viewport_size(dict(width=w,height=988))
        page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), name
        page.screenshot(path=out/(name+".png"),full_page=True)

    for w in (1280,390,320,800):
        picture("example-"+str(w),w)
    assert page.is_disabled("#first") and page.is_hidden("#host")
    inspect_page(page,SAVED/"slower-5ns",False)
    assert not errors, errors
    print("Offline example, scope, packets, PCAP and four widths pass",flush=True)
    if not folder:
        return
    run = json.loads((folder/"run.json").read_bytes())
    page.set_viewport_size(dict(width=width,height=988))
    page.select_option("#mode","slower" if run["offset"]>0 else "faster")
    page.select_option("#ps",str(run.get("delay_ps",0)))
    click("#start")
    assert page.is_disabled("#send button") and page.is_disabled("#mode")
    click("#reset")
    assert page.is_enabled("#mode") and page.is_disabled("#first")
    click("#start")
    started = monotonic()
    page.locator("#first:enabled, #error:not([hidden])").wait_for(state="attached",timeout=5_400_000)
    assert page.is_hidden("#error"),page.inner_text("#error")
    assert "SPI stopped" in page.inner_text("#status"),page.inner_text("#status")
    print("Boot and SPI prefix digests match in",round(monotonic()-started,1),"s",flush=True)
    picture("ready",width)
    click("#shuffle")
    page.fill("#first","aabbccddeeff0011")
    page.fill("#second","AA BB CC DD EE FF 00 11")
    click("#send button[type=submit]")
    assert page.is_visible("#error") and page.is_enabled("#first")
    for name,value in zip(("first","second"),run["reports"],strict=True):
        page.fill("#"+name,value)
    page.set_checked("#fault",run["lost_ack"])
    click("#send button[type=submit]")
    page.locator("#host:not([hidden]), #error:not([hidden])").wait_for(state="attached",timeout=1_800_000)
    assert page.is_hidden("#error"),page.inner_text("#error")
    assert page.inner_text("#badge")=="Live run complete"
    picture("live",width)
    receipt = inspect_page(page,folder,True)
    click("#reset")
    assert page.is_disabled("#first") and page.is_hidden("#host") and page.is_enabled("#start")
    assert not errors,errors
    print("Pins, reports, clocks, retries and exported Ethernet frames pass",receipt,flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--compare",type=Path)
    p.add_argument("--width",type=int,default=1280)
    a = p.parse_args()
    assert __debug__
    a.out.mkdir()
    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=a.chromium)
        context = browser.new_context(offline=True,accept_downloads=True)
        try:
            exercise(context.new_page(),a.html.resolve(),a.out,a.compare,a.width)
        finally:
            context.close()
            browser.close()
