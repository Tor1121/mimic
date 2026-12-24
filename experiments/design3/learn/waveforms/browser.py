# SPDX-License-Identifier: Apache-2.0
"""Audit exported core records against the wire CSV and an independent UART decoder."""
from argparse import ArgumentParser
from pathlib import Path
from struct import iter_unpack
import subprocess

from playwright.sync_api import sync_playwright


def audit(sender,receiver,csv,mode,lane,msg):
    a,b=(list(iter_unpack("<HHBBIHB3x",x)) for x in (sender,receiver))
    a,b=a[396:],b[130:]
    assert len(a)==len(b)==3830
    assert {row[2] for row in a}=={0}
    header,*rows=csv.decode("ascii").splitlines()
    assert header=="clk,sender_cs_sck_dq,receiver_cs_sck_dq,uart_mask" and len(rows)==3816
    data=[]
    changes=[]
    writes=[]
    for j,row in enumerate(rows):
        clock,tx,rx,serial=map(int,row.split(","))
        assert clock==j
        assert tx==(a[j+13][5]&31)<<1 | a[j+13][5]>>8&1
        assert a[j+13][6]==31 and b[j+14][6]==0
        assert serial==b[j+14][5]>>12
        assert (serial | (1<<lane))==15
        if tx!=rx:
            assert tx^rx==4
            changes.append(j)
        data.append(serial>>lane&1)
        _,_,flag,addr,word,_,_=b[j+14]
        assert flag in (0,2)
        if flag:
            assert addr==38+16*lane and word==(word&255)*0x01010101
            writes.append(word&255)
    assert len(changes)==(6 if mode=="jumper" else 0)
    expected=[]
    for i in range(3):
        payload=list(bytes.fromhex(msg))
        if mode=="jumper" and i==0 or mode=="lesson":
            payload[0]^=16
        if mode=="missing-clock":
            payload.pop()
        expected.append(payload)
    values=[]
    t=0
    while t<len(data):
        if data[t]:
            t+=1
            continue
        assert t+40<=len(data) and data[t+36]==1
        assert all(len(set(data[i:i+4]))==1 for i in range(t,t+40,4))
        values.append(sum(data[t+4*n+4]<<n for n in range(8)))
        t+=40
    assert values==writes==sum(expected,[])
    return [" ".join(f"{x:02X}" for x in seq) or "—" for seq in expected]


def exercise(page,args):
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
    page.on("request",lambda r:errors.append(r.url) if not r.url.startswith("blob:") else None)
    page.set_default_timeout(120000)
    page.set_content(args.html.read_text())
    page.click("#teachTab")
    page.wait_for_selector("#teachRun:enabled")
    assert page.inner_text("#teachWait")=="198 clocks"
    page.click("#teachCable")

    def save(key):
        with page.expect_download() as result:
            page.click("#"+key)
        path=result.value.path()
        return path.read_bytes()

    def run(mode,lane,msg):
        page.wait_for_selector("#pairRun:enabled")
        assert "3,816 clocks" in page.inner_text("#pairNote"),(page.inner_text("#pairNote"),errors)
        assert page.inner_text("#pairBadge")==("Match" if mode=="clean" else "Changed")
        a,b,csv=(save(k) for k in ("pairA","pairB","pairCSV"))
        expected=audit(a,b,csv,mode,lane,msg)
        assert expected==page.locator("#pairRows b").all_text_contents()
        for tape in (a,b):
            for sim in args.sim:
                out=subprocess.run([sim],input=tape,capture_output=True)
                assert out.returncode==0 and out.stdout==f"{len(tape)//16} clocks identical\n".encode(),out
        assert not errors,errors
        print(mode,lane,expected,flush=True)

    run("clean",2,"4F 4B 21")
    for mode,lane,msg in [("jumper",1,"41220C"),("lesson",3,"00F1"),("missing-clock",0,"6F")]:
        page.fill("#pairHex",msg)
        page.select_option("#pairLane",index=lane)
        page.select_option("#pairChange",value=mode)
        assert page.is_disabled("#pairA")
        page.click("#pairRun")
        run(mode,lane,msg)
        if mode=="jumper":
            for width in (320,375,620,840,960,1280):
                page.set_viewport_size({"width":width,"height":920})
                assert page.locator("body").evaluate("e=>e.scrollWidth")<=width
                if args.pictures and width in (375,1280):
                    page.screenshot(path=args.pictures/f"link-{width}.png",full_page=True)
            page.locator("#pairRows button").last.click()
            assert page.inner_text("#pairIndex")=="Trip 3 / 3"
            page.locator("#pairTrips button").nth(1).click()
            assert page.inner_text("#pairIndex")=="Trip 2 / 3"
    page.fill("#pairHex","0C1")
    page.click("#pairRun")
    page.wait_for_selector("#pairRun:enabled")
    assert "whole bytes" in page.inner_text("#pairNote") and page.is_disabled("#pairB")
    page.click("#pairReset")
    page.wait_for_selector("#pairRun:enabled")
    assert page.inner_text("#pairBadge")=="Match"
    page.click("#turnTab")
    page.click("#teachTab")
    assert page.is_visible("#pairHex")
    page.click("#teachSimple")
    assert page.is_visible("#teachTable")
    assert not errors,errors
    print("Four waveforms decoded, eight records matched",len(args.sim),"simulators")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--html",type=Path,default=Path(__file__).resolve().parents[2]/"viewer/mimic.html")
    parser.add_argument("--chromium")
    parser.add_argument("--pictures",type=Path)
    parser.add_argument("--sim",action="append",type=Path,default=[])
    opts=parser.parse_args()
    if opts.pictures:
        opts.pictures.mkdir()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=opts.chromium,timeout=180000)
        context=browser.new_context(offline=True,viewport={"width":1280,"height":920})
        exercise(context.new_page(),opts)
        browser.close()
