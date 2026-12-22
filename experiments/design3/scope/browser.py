# SPDX-License-Identifier: Apache-2.0
"""Exercise the eight-tab viewer with a real browser, including its exported replays."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


def exercise(browser, args):
    page = browser.new_page(accept_downloads=True,viewport=dict(width=1280,height=880),offline=True)
    page.set_default_timeout(180_000)
    errors = []
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.on("console",lambda msg:errors.append(msg.text) if msg.type=="error" else None)
    page.on("request",lambda request:errors.append(request.url) if not request.url.startswith("blob:") else None)
    page.set_content(args.html.read_text())
    click, read = page.click, page.inner_text
    click("#scopeTab")
    page.wait_for_selector("#scopeResult:visible")
    assert page.locator("header nav button").count() == 8
    assert read("#scopeStatus")=="Match" and read("#scopeOverlap")=="66"
    assert read("#scopeCursor")=="20" and "4,096" in read("#scopeSamples")
    print(read("#scopeNote"),flush=True)
    assert not errors,errors

    def download(button, word="bin"):
        with page.expect_download() as save:
            click("#scope"+button)
        path=save.value.path()
        assert save.value.suggested_filename.endswith("."+word)
        raw=path.read_bytes()
        if word=="bin":
            assert raw and not len(raw)%16
            for simulator in args.sim:
                p=subprocess.run([simulator],input=raw,capture_output=True,check=True,timeout=180)
                assert p.stdout==f"{len(raw)//16} clocks identical\n".encode()
        return raw

    def screen(label, widths):
        for size in widths:
            page.set_viewport_size(dict(width=size,height=890))
            page.wait_for_function("""() => {
              const svg=document.getElementById("scopeWaves");
              return Math.abs(svg.viewBox.baseVal.width-svg.getBoundingClientRect().width)<1.25;
            }""")
            width=page.locator("body").evaluate("e=>e.scrollWidth")
            assert width<=size, (label,size,width)
            assert page.locator("header nav button").evaluate_all(
                "els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)"),(label,size)
            if args.pictures and size in (375,1280):
                page.screenshot(path=args.pictures/f"{label}-{size}.png",full_page=True)
            assert not errors,errors
        print("checked widths",label,*widths,flush=True)

    def run():
        click("#scopeRun")
        page.wait_for_selector("#scopeRun:enabled")
        assert "without host" in read("#scopeNote"),read("#scopeNote")
        assert not errors,errors

    screen("clean",[320,375,480,690,768,920,940,1024,1150,1280])
    assert download("Raw","raw") == (HERE/"both.raw").read_bytes()
    a=download("A")
    b=download("B")
    for i in range(4):
        click(f"#scopePicks button:nth-child({i+1})")
        assert page.locator("#scopePicks [aria-pressed=true]").count()==1
    page.locator("#scopePosition").focus()
    page.keyboard.press("Home")
    assert read("#scopeWhen")=="Clock -679"
    page.keyboard.press("End")
    assert read("#scopeWhen")=="Clock 3,416"
    page.locator("#scopeOverview").click(position={"x":220,"y":16})
    assert read("#scopeWhen")!="Clock 3,416"
    page.locator("#scopeWaves").click(position={"x":80,"y":20})
    page.select_option("#scopeFault","negative")
    assert page.is_disabled("#scopeRaw")
    run()
    assert read("#scopeStatus")=="Rejected" and "fourth probe" in read("#scopeDetail")
    assert download("Raw","raw")== (HERE/"negative.raw").read_bytes()
    assert download("A")==a and download("B")!=b
    screen("negative",[375,1280])
    page.select_option("#scopeWidth","3")
    run()
    assert read("#scopeStatus")=="Unseen" and read("#scopeCursor")=="10"
    assert download("Raw","raw")== (HERE/"one.raw").read_bytes()
    page.select_option("#scopeWidth","4")
    page.select_option("#scopeFault","coherent")
    run()
    assert download("Raw","raw")== (HERE/"coherent.raw").read_bytes()
    assert read("#scopeStatus")=="Rejected"
    assert page.locator("#scopeNet .bad").count()==1
    assert read("#scopeNet .bad")=="7E"
    page.fill("#scopeMessage","GG")
    click("#scopeRun")
    page.wait_for_selector("#scopeNote.error")
    assert "eight bytes" in read("#scopeNote") and page.is_disabled("#scopeA")
    page.fill("#scopeMessage","01 0F FF FF FF 00 0B A0")
    page.fill("#scopeWait","7109")
    page.select_option("#scopeFault","clean")
    run()
    assert read("#scopeStatus")=="Match"
    assert page.locator("#scopeUsb").text_content()=="010FFFFFFF000BA0"
    assert download("A")!=a and download("B")!=b
    assert page.locator("#scopeUsb").text_content()==page.locator("#scopeNet").text_content()
    click("#pageTab")
    assert page.is_hidden("#capturePanel") and page.is_visible("#arb")
    click("#scopeTab")
    assert page.is_visible("#capturePanel") and page.is_hidden("#arb")
    assert "7,109" in read("#scopeNote")
    click("#scopeReset")
    page.wait_for_selector("#scopeRun:enabled")
    raw=download("Raw","raw")
    assert sha256(raw).hexdigest()==json.loads((HERE/"four.json").read_bytes())["clean"]["recording"]
    click("#benchTab")
    page.wait_for_selector("#benchRun:enabled")
    for mode, a, b, reason in [
        ("mov-old", "—", "—", "ignored the hidden bit"),
        ("mov-release", "58000000", "A7000000", "hidden enable bit was zero"),
        ("mov-drive", "—", "—", "hidden bit enabled MOV"),
    ]:
        page.select_option("#benchMode",mode)
        click("#benchRun")
        page.wait_for_selector("#benchRun:enabled")
        assert (read("#benchAtA"),read("#benchAtB")) == (a,b), read("#benchMessage")
        assert reason in read("#benchObservation"),read("#benchObservation")
    click("#scopeTab")
    assert read("#scopeStatus")=="Match" and read("#scopeOverlap")=="66"
    assert not errors,errors
    print("Four captures, fresh bytes, raw samples, native exports and three MOV modes passed.")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("--html",type=Path,default=HERE.parent/"viewer"/"mimic.html")
    p.add_argument("--chromium")
    p.add_argument("--pictures",type=Path)
    p.add_argument("--sim",action="append",type=Path,default=[])
    args=p.parse_args()
    if args.pictures:
        args.pictures.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as api:
        browser=api.chromium.launch(executable_path=args.chromium,timeout=180_000)
        try:
            exercise(browser,args)
        finally:
            browser.close()
