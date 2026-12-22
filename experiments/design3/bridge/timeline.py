# SPDX-License-Identifier: Apache-2.0
"""Turn two verified pin recordings into an offline, self-contained packet timeline."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path

from audit_bridge import inspect, read


STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f4f5ef;color:#193537;font:16px/1.45 system-ui,sans-serif}
main{max-width:1020px;margin:auto;padding:23px 20px 40px}
header{background:#113d3c;color:white;padding:24px 28px;border-radius:12px}
h1,h2,p{margin:0 0 8px}h1{font-size:clamp(24px,4vw,38px);letter-spacing:-.03em}
h2{font-size:18px;margin-top:28px}header small{color:#bce7c2;letter-spacing:.07em}
header p{margin:0;color:#d3e9df}summary{cursor:pointer;color:#086554;font-weight:650;padding:10px 0}
details{margin:14px 0}table{font-size:14px;background:white;width:100%;border-collapse:collapse}
th,td{text-align:left;vertical-align:middle;border-bottom:1px solid #dce6de;padding:7px 10px}
th{color:#355751;background:#e3eae4;font-size:13px}td{font-variant-numeric:tabular-nums}
code{font:14px ui-monospace,monospace;white-space:nowrap}b{color:#07614d}
.scroll{overflow:auto}.muted{color:#58706e}.bad{color:#924214;background:#fff2db}
svg{display:block;width:100%;height:auto}text{font:13px system-ui,sans-serif;fill:#315052}
.metric{background:#fff;border:1px solid #dce6de;padding:8px;border-radius:8px}
.legend{display:flex;flex-wrap:wrap;gap:15px;font-size:13px;margin-left:10px}
.legend span:before{content:'';display:inline-block;width:11px;height:11px;margin-right:5px;background:var(--c)}
footer{font-size:13px;color:#476662;margin-top:24px;overflow-wrap:anywhere}footer code{white-space:normal}
@media screen and (max-width:740px){
main{padding:15px 12px 25px}header{padding:17px 14px}details{margin:3px 0}h2{margin-top:20px}
.legend{margin:0;gap:5px 12px;justify-content:center}.long{display:none}
text{font-size:19px}
table,tbody{display:block}table{font-size:13px}thead{position:absolute;clip-path:inset(50%);width:1px;overflow:hidden}
tr{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));padding:5px 0;border-bottom:1px solid #dce6de}
tr:nth-child(even){background:#f0f6f3}td{border:0;padding:3px 6px;overflow-wrap:anywhere}
td:before{display:block;content:attr(data-label);color:#456663;font-size:12px;font-weight:650}
.boot td:last-child,.rx td:nth-child(3),.poll td:nth-child(4){grid-column:1/-1}
.boot td:last-child:empty,.poll tr.silent td:nth-child(n+4){display:none}
.rx tr{grid-template-columns:repeat(2,minmax(0,1fr))}
.poll tr{grid-template-columns:28% 32% 40%}.poll td:last-child{grid-column:span 2}
}
@media screen and (max-width:560px){text{font-size:24px}}
@media screen and (max-width:455px){text{font-size:29px}}
@media screen and (max-width:370px){text{font-size:34px}.boot td{padding-inline:3px;font-size:12px}}
@media print{body{background:white}main{padding:0}header{background:white;color:#113d3c}
header small,header p{color:#315052}svg{min-width:0}.scroll{overflow:visible}}
"""


def table(kind, keys, rows):
    out = [f'<div class="scroll"><table class="{kind}"><thead><tr>']
    out.extend(f'<th scope="col">{key}</th>' for key in keys)
    out.append("</tr></thead><tbody>")
    for row in rows:
        out.append('<tr class="silent">' if kind == "poll" and row[2] == "NAK" else "<tr>")
        out.extend(f'<td data-label="{key}">{v}</td>' for key, v in zip(keys, row, strict=True))
        out.append("</tr>")
    return "".join(out) + "</tbody></table></div>"


def control_row(packet):
    name, data = packet["name"], packet["value"]
    if name in ("IN", "OUT", "SETUP"):
        data = f"address {data & 127}, endpoint {data >> 7}"
    elif name.startswith("DATA") and not data:
        data = "zero bytes"
    return f'{packet["k"]:,}', f'{packet["end"]:,}', packet["source"], name, data if data is not None else ""


def chart(rows, missing):
    colors = {"Host": "#3661a4", "Device": "#028375", "Ethernet TX": "#255051", "Masked ACK": "#c45c1f"}
    height = 52*len(rows) + 89
    svg = [f'<svg viewBox="0 0 900 {height}" role="img" aria-label="Packet timing relative to SOF">']
    for i, row in enumerate(rows):
        base = row["sof"]["k"]
        y = 34 + 52*i
        label = f'Frame {row["sof"]["value"]}'
        svg.append(f'<text x="10" y="{y+14}"><tspan class="long">Frame </tspan>{row["sof"]["value"]}</text>')
        svg.append(f'<path d="M112 {y+20}h760" stroke="#c7d8cc"/>')

        def bar(kind, name, start, end, slot):
            x, width = 112+(start-base)*.18, (end-start)*.18
            tooltip = escape(f"{label} · {name} · clocks {start:,}–{end-1:,}")
            svg.append(f'<rect x="{x:.2f}" y="{y+slot}" width="{width:.2f}" height="13" '
                       f'rx="2" fill="{colors[kind]}"><title>{tooltip}</title></rect>')

        for key in ("sof", "token", "response", "ack"):
            if key not in row:
                continue
            packet = row[key]
            kind = packet["source"].title()
            if missing and packet["start"] == missing[0]:
                kind = "Masked ACK"
            bar(kind, packet["kind"].upper(), packet["start"], packet["end"], 0)
        if "tx" in row:
            bar("Ethernet TX", "Ethernet TX", *row["tx"], 25)
            svg.append(f'<text class="long" x="112" y="{y+36}">{row["overlap"]} clocks together</text>')
    for i in range(5):
        svg.append(f'<text x="{112+180*i}" y="{height-24}" text-anchor="middle">+{i*1000}</text>')
    svg.append("</svg>")
    legend = "".join(f'<span style="--c:{color}">{kind}</span>' for kind, color in colors.items()
                     if kind != "Masked ACK" or missing)
    return f'<div class="metric"><div class="legend">{legend}</div><div class="scroll">{"".join(svg)}</div></div>'


def page(host, device, quick=False, lose=True):
    packets = []
    result = inspect(host, device, quick=quick, lose=lose, packets_out=packets)
    n = result["boot"]["packet_count"]
    missing = result["masked"]
    controls = table("boot", ("First K", "End", "Sender", "Packet", "Value"),
                     (control_row(p) for p in packets[:n]))
    inputs = table("rx", ("First high", "IP ID", "Eight payload bytes", "UDP", "Ethernet FCS"),
                   ((f'{p["first_high"]:,}', p["id"], f'<code>{p["carried"]}</code>',
                     "<b>Valid</b>" if p["udp_valid"] else '<strong class="bad">Rejected</strong>',
                     p["raw"][-8:]) for p in result["inputs"]))
    rows = []
    frames = iter(result["forwarded"])
    for row in result["polls"]:
        sof, response = row["sof"], row["response"]
        ack, target = "—", "—"
        if "ack" in row:
            masked = missing and missing[0] == row["ack"]["start"]
            ack = '<strong class="bad">Masked</strong>' if masked else "Delivered"
            if "tx" in row:
                target = f'<b>Sent</b> · <code>{next(frames)[-8:]}</code>'
            else:
                target = "Duplicate suppressed"
        rows.append((sof["value"], f'{row["token"]["k"]:,}', response["kind"].upper(),
                     f'<code>{response["value"]}</code>', ack, target))
    polls = table("poll", ("SOF", "IN clock", "Reply", "USB data", "ACK", "Output · FCS"), rows)
    first, second = (p["overlap"] for p in result["polls"] if "tx" in p)
    overlap = f"{first} clocks in each case" if first == second else f"{first} and {second} clocks respectively"
    profile = "Accelerated test · 8,192 clocks per frame" if quick else "48 MHz · 48,000 clocks per USB frame"
    ack_note = ("The host sends the first report ACK normally. The peripheral sees idle during it."
                if missing else "Both report ACKs reach the peripheral.")
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Network → USB → network</title><style>{STYLE}</style><main>
<header><small>{profile}</small><h1>Network → USB → network</h1>
<p>Two chips. {result["packet_count"]} decoded USB packets. Two new Ethernet frames.</p></header>
<h2>USB startup at address zero</h2>
<p>The host assigns address 11 and selects configuration 1. The final status ACK ends at
clock {result["status_end"]:,}. Peripheral software switches programs from clock {result["switch"]:,}
to {result["armed"]:,}. Neither side uses the register bus during forwarding.</p>
<details><summary>Inspect all {n} startup packets</summary>{controls}</details>
<h2>Ethernet into the peripheral</h2>
<p>All three frames pass the Ethernet and IPv4 checks. One damaged payload fails the UDP check.</p>{inputs}
<h2>Interrupt endpoint 1</h2>{polls}
<h2>USB drive and the new Ethernet frames</h2>
<p>Rows show frame numbers. The scale counts 48 MHz clocks from the first K of each SOF.
The host drives both pairs for <b>{overlap}</b>. {ack_note}</p>{chart(result["polls"], missing)}
<footer>Decoded from simulated pin and register traces. Clock zero follows host enable.
Ends are exclusive. Frame checksums are in transmission order. SHA-256 of each uncompressed trace
<p>Host <code>{result["host_sha256"]}</code><br>Device <code>{result["device_sha256"]}</code></p></footer>
</main></html>
"""


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("host", type=Path)
    p.add_argument("device", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--quick", action="store_true")
    p.add_argument("--no-loss", action="store_true")
    args = p.parse_args()
    html = page(read(args.host), read(args.device), quick=args.quick, lose=not args.no_loss)
    with args.out.open("x", encoding="utf-8") as f:
        f.write(html)
