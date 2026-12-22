# SPDX-License-Identifier: Apache-2.0
"""Exercise the single HTML file offline. Replay each downloaded pin trace independently."""
import argparse
from binascii import crc32
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import subprocess
import sys

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
VIEW = HERE.parent / "viewer"
sys.path.insert(0, str(VIEW))
from decode_turn import datagram


def pcap(raw, words, bad):
    assert unpack_from("<IHHIIII", raw) == (0xa1b23c4d, 2, 4, 0, 0, 65535, 1)
    off = 24
    last = 0
    for returning, (word, n) in enumerate(zip(words, (70, 60), strict=True)):
        sec, ns, stored, size = unpack_from("<4I", raw, off)
        off += 16
        assert sec == 0 and last < ns < 214000 and size == stored == n
        last = ns
        record = raw[off:off+n]
        framed = record + crc32(record).to_bytes(4, "little")
        assert datagram(framed, bool(returning), bad and returning) == word
        off += n
    assert off == len(raw)


def exercise(page, args):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("request", lambda req: errors.append(req.url) if not req.url.startswith("blob:") else None)
    page.set_default_timeout(90000)
    page.set_content(args.html.read_text())
    page.wait_for_selector("#labRun:enabled")
    text, click = page.inner_text, page.click
    seen = set()

    def check_size(name):
        for w in [320, 375, 768, 1280]:
            page.set_viewport_size({"width": w, "height": 920})
            width = page.locator("body").evaluate("el => el.scrollWidth")
            assert width <= w, (name, w, width)
            if args.pictures and w in (375, 1280):
                page.screenshot(path=args.pictures / f"{name}-{w}.png", full_page=True)
            assert not errors, errors
        print("widths OK", name, flush=True)

    def download(button, extension="bin"):
        with page.expect_download() as save:
            click("#" + button)
        assert save.value.suggested_filename.endswith("." + extension)
        data = save.value.path().read_bytes()
        assert data
        if extension == "bin":
            n = len(data) // 16
            assert n * 16 == len(data)
            for command in args.sim:
                output = subprocess.run([command], input=data, capture_output=True, timeout=180)
                assert output.returncode == 0, (command, output.stdout, output.stderr)
                assert output.stdout == f"{n} clocks identical\n".encode()
            key = sha256(data).hexdigest()
            assert key not in seen, key
            seen.add(key)
            print(save.value.suggested_filename, n, key, flush=True)
        return data

    page.fill("#labData", "00")
    click("#labRun")
    assert "eight hex bytes" in text("#labNote")
    request = bytes.fromhex("05 3c a6 00 35 5a ff e3")
    reply = bytes.fromhex("ec 98 01 55 00 f0 80 fc")
    page.fill("#labData", request.hex(" "))
    for fault, verdict in [("", "Exchange complete"), ("udp", "Packet rejected"),
                           ("usb_crc", "Packet rejected"), ("no_ack", "Delivery unconfirmed")]:
        page.fill("#labBack", reply.hex() if fault else "")
        answer = reply if fault else bytes(b ^ 165 for b in request[::-1])
        page.select_option("#labFault", value=fault)
        click("#labRun")
        page.wait_for_selector("#labRun:enabled")
        assert "12,391 clocks" in text("#labNote"), text("#labNote")
        assert text("#turnVerdict") == verdict
        raw = download("labBinary")
        assert len(raw) == 12391 * 16
        assert set(raw[2148*16+4:-3*16:16]) <= {0, 1}
        if fault != "usb_crc":
            pcap(download("labPackets", "pcap"), (request, answer), fault == "udp")
        else:
            assert not page.locator("#labPackets").is_visible()
        if fault in ("", "no_ack"):
            assert bytes.fromhex(text("#ansUsb")) == answer
        if not fault:
            check_size("exchange")
            page.locator("#turnCases button").first.click()
            assert "socket" in text("#turnIntro")
            click("#labShow")
            assert bytes.fromhex(text("#ansUsb")) == answer

    click("#pageTab")
    for button, span in [("warnNow", 99), ("warnLater", 296)]:
        click("#" + button)
        page.wait_for_selector("#warnRun:enabled")
        assert f"after {span} clocks" in text("#warnNote"), text("#warnNote")
        assert len(download("warnSave")) == 2908 * 16
    click("#warnFair")
    assert "waiting through" in text("#warnNote")
    download("warnSave")
    click("#warnLayers")
    click("#warnFair")
    page.fill("#warnInput", "300")
    click("#warnRun")
    page.wait_for_selector("#warnRun:enabled")
    assert "request at 304" in text("#warnNote")
    check_size("pages")
    page.fill("#warnInput", "9")
    click("#warnRun")
    assert "10 to 300" in text("#warnNote")
    click("#warnOriginal")
    assert not page.locator("#warnSave").is_visible()

    click("#teachTab")
    page.wait_for_selector("#teachRun:enabled")
    assert text("#teachWait") == "198 clocks", text("#teachNote")
    assert text("#teachMatch") == "32 / 32 words"
    check_size("learn")
    click("#teachNext")
    page.wait_for_selector("#teachRun:enabled")
    assert text("#teachWait") == "395 clocks", text("#teachNote")
    assert "Key 3 produced B" in text("#teachExplain")
    assert "0xE00B" in text("#teachDecode")
    page.locator("#teachMap button").last.click()
    assert "Key F" in text("#teachDecode")
    assert "0xE00C" in text("#teachDecode")
    assert len(download("teachFair")) > len(download("teachFixed"))
    click("#teachSwap")
    page.wait_for_selector("#teachRun:enabled")
    assert "Key 3 produced 9" in text("#teachExplain")
    page.fill("#teachTable","123456789ABCDEF")
    assert page.locator("#teachFair").is_disabled()
    page.fill("#teachKeys","ABABABA")
    click("#teachRun")
    page.wait_for_selector("#teachRun:enabled")
    assert "Key A produced A" in text("#teachExplain"), text("#teachNote")
    click("#teachForward")
    assert "Key B produced B" in text("#teachExplain")
    page.fill("#teachKeys","0")
    click("#teachRun")
    page.wait_for_selector("#teachRun:enabled")
    assert "keys" in text("#teachNote")
    click("#teachReset")
    page.wait_for_selector("#teachRun:enabled")
    assert text("#teachWait") == "198 clocks"

    click("#benchTab")
    page.wait_for_selector("#benchRun:enabled")
    original = page.input_value("#codeB")

    def words(a, b):
        page.wait_for_selector("#benchRun:enabled")
        assert text("#benchAtA") == a and text("#benchAtB") == b, text("#benchMessage")
        assert "Counter reads matched" in text("#benchMessage")

    words("59000000", "A6000000")
    check_size("program")
    click("#benchNext")
    assert "CLK 7 " in text("#benchStamp")
    click("#benchBack")
    page.locator("#benchZoom button").last.click()
    page.locator("#benchClock").focus()
    page.keyboard.press("End")
    assert page.locator("#benchNext").is_disabled()
    for mode in ["legacy", "sticky"]:
        page.select_option("#benchMode", mode)
        assert page.locator("#benchA").is_disabled()
        click("#benchRun")
        if mode == "legacy":
            words("59000000", "A6000000")
        else:
            words("58000000", "A7000000")
        assert len(download("benchA")) == len(download("benchB")) == 544 * 16
    assert original in download("benchSources", "pio").decode()
    page.select_option("#benchMode", "off")
    for old, new, a, b in [("!x", "x", "A6000000", "A6000000"),
                           ("nop [3]", "nop [0]", "00000000", "FF000000")]:
        page.fill("#codeB", original.replace(old, new))
        click("#benchAgain")
        words(a, b)
        download("benchA")
    page.fill("#codeB", ".program bad\nset x, 500")
    click("#benchRun")
    page.wait_for_selector("#benchRun:enabled")
    assert not page.locator("#benchScope").is_visible()
    assert "B · " in text("#benchMessage")
    assert page.locator("#codeB").evaluate("e => e.value.substr(e.selectionStart)") == "set x, 500"
    click("#benchExample")
    words("59000000", "A6000000")
    page.fill("#wordA", "")
    click("#benchRun")
    words("—", "—")
    assert "waiting" in text("#benchObservation")
    assert not errors, errors
    print(f"{len(seen)} distinct pin recordings checked in {len(args.sim)} external simulators")


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html", type=Path, default=VIEW/"mimic.html")
    p.add_argument("--chromium", help="Path to a local browser or omit for the default")
    p.add_argument("--pictures", type=Path, help="Optional directory for eight screenshots")
    p.add_argument("--sim", action="append", default=[], type=Path)
    args = p.parse_args()
    if args.pictures:
        args.pictures.mkdir()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=args.chromium)
        context = browser.new_context(offline=True, viewport={"width":1280, "height":920})
        exercise(context.new_page(), args)
        browser.close()


if __name__ == "__main__":
    main()
