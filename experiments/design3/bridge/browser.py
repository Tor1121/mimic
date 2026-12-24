# SPDX-License-Identifier: Apache-2.0
"""Offline browser regression for the full bridge timeline and its companion receipt."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


def content(page, receipt):
    """Match all polling timestamps and both sets of checksums to the receipt."""
    assert page.title() == "Network → USB → network"
    assert not page.locator("script,iframe,link,img").count()
    assert page.locator("footer code").all_text_contents() == [
        receipt["host_sha256"], receipt["device_sha256"]]
    assert "83 decoded USB packets" in page.inner_text("header")
    assert receipt["packet_count"] == 83 and receipt["boot"]["packet_count"] == 59
    assert page.locator("table").count() == 3
    rows = page.evaluate("""() => Array.from(document.querySelectorAll("tbody"),
        body => Array.from(body.rows, row => Array.from(row.cells, cell => cell.textContent)))""")
    startup, network, polls = rows
    assert len(startup) == 59
    assert [int(row[0].replace(",", "")) for row in startup if row[3] == "SOF"] == receipt["boot"]["sof_k"]
    assert startup[-1][1:4] == [f'{receipt["status_end"]:,}', "host", "ACK"]
    assert all(row[3] in ("IN", "OUT", "DATA0", "DATA1", "SETUP", "ACK", "SOF") for row in startup)
    for actual, expect in zip(network, receipt["inputs"], strict=True):
        assert actual == [f'{expect["first_high"]:,}', expect["id"], expect["carried"],
                          "Valid" if expect["udp_valid"] else "Rejected", expect["raw"][-8:]]
    frames = iter(receipt["forwarded"])
    labels = []
    for actual, expect in zip(polls, receipt["polls"], strict=True):
        sof, response = str(expect["sof"]["value"]), expect["response"]
        ack, tx = "—", "—"
        if "ack" in expect:
            window = [expect["ack"][key] for key in ("start", "end")]
            ack = "Masked" if receipt["masked"] == window else "Delivered"
            tx = "Sent · " + next(frames)[-8:] if expect["fresh"] else "Duplicate suppressed"
        assert actual == [sof, f'{expect["token"]["k"]:,}', response["kind"].upper(),
                          response["value"], ack, tx]
        for key in ("sof", "token", "response", "ack", "tx"):
            if key not in expect:
                continue
            item = expect[key]
            if key == "tx":
                kind, (on, off) = "Ethernet TX", item
            else:
                kind, on, off = item["kind"].upper(), item["start"], item["end"]
            labels.append(f"Frame {sof} · {kind} · clocks {on:,}–{off-1:,}")
    assert next(frames, None) is None
    assert len(labels) == 26 and page.locator("svg rect title").all_text_contents() == labels


def geometry(page, width):
    """Check the page, text inside the SVG and the contents of each local scroll area."""
    findings = page.evaluate("""() => {
        const root = document.documentElement;
        if (root.scrollWidth > root.clientWidth) throw Error("page overflow at " + root.clientWidth);
        const svg = document.querySelector("svg"), box = svg.viewBox.baseVal;
        const bars = Array.from(svg.querySelectorAll("rect"), r => r.getBBox());
        const labels = Array.from(svg.querySelectorAll("text"));
        for (const node of labels) {
            if (!node.getClientRects().length) continue;
            const t = node.getBBox();
            if (t.x < 0 || t.y < 0 || t.x+t.width > box.width || t.y+t.height > box.height)
                throw Error("clipped chart label " + node.textContent + " " +
                    JSON.stringify([t.x, t.y, t.width, t.height, box.width, box.height]));
            if (bars.some(b => b.x+b.width > t.x && t.x+t.width > b.x &&
                               b.y+b.height > t.y && t.y+t.height > b.y))
                throw Error("bar covers label " + node.textContent);
        }
        for (const cell of document.querySelectorAll("td")) {
            const hidden = cell.closest("tr").matches(".silent") && cell.cellIndex >= 3;
            if (!cell.getClientRects().length && cell.textContent && !hidden)
                throw Error("hidden data " + cell.textContent);
            if (cell.scrollWidth > cell.clientWidth + 1)
                throw Error("cell overflow " + cell.textContent);
        }
        return Array.from(document.querySelectorAll(".scroll"), el => {
            const distance = el.scrollWidth - el.clientWidth;
            el.scrollLeft = distance;
            if (Math.abs(el.scrollLeft - distance) > 1) throw Error("unreachable column");
            el.scrollLeft = 0;
            return distance;
        });
    }""")
    assert len(findings) == 4
    assert not any(findings), (width, findings)
    return findings


def exercise(browser, options):
    source = options.html.read_bytes()
    receipt = json.loads(options.receipt.read_bytes())
    print("HTML SHA-256", sha256(source).hexdigest(), flush=True)
    errors = []
    page = browser.new_page(offline=True)
    page.set_default_timeout(180000)
    page.on("request", lambda req: errors.append(req.url))
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.set_content(source.decode("utf-8"))
    content(page, receipt)
    button = page.locator("details summary")
    last = page.locator("details tbody tr").last
    for width in (320, 375, 412, 768, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        assert not last.is_visible()
        button.click()
        assert last.is_visible()
        distances = geometry(page, width)
        button.press("Enter")
        assert not last.is_visible()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        if options.pictures and width in (375, 1440):
            page.screenshot(path=options.pictures / f"bridge-{width}.png", full_page=True)
        assert not errors, errors
        print("Width", width, "local horizontal scroll distances", distances, flush=True)
    page.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, default=HERE/"timeline.html")
    parser.add_argument("--receipt", type=Path, default=HERE/"c2.json")
    parser.add_argument("--pictures", type=Path)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    if args.pictures:
        args.pictures.mkdir()
    with sync_playwright() as api:
        chrome = api.chromium.launch(executable_path=args.chromium, timeout=180000)
        try:
            exercise(chrome, args)
        finally:
            chrome.close()
