# SPDX-License-Identifier: Apache-2.0
"""Compare the three pin captures and independently decode both wires."""
from argparse import ArgumentParser
from hashlib import sha256
import gzip
import json
from pathlib import Path

from check_channels import DUAL, check_pads, content, expected, fr, frame_bytes, judge, wire
from later import PINS, check_input, need
from original import pins


def peer():
    frames = [content(80+k, 4) for k in range(3)]
    data = [frame_bytes(c) for c in frames]
    lines = [fr.line_bits(d, "B") for d in data]
    lines[1][6 + 70 + 5] ^= 1
    rx = wire(lines, lead=120)
    # Keep the sender's original trailer and flip just the received data bit.
    frames[1]["payload"][2] ^= 16
    wanted = [expected(c, "B") for c in frames]
    wanted[1][-3] = f"Frame CRC: 0x{fr.frame_crc(data[1], 'B'):X} (bad)"
    decoded = judge(rx, "B")
    need(decoded == sum(wanted, []), "Independent receiver disagrees on channel B")
    return rx, decoded, [frame_bytes(c) for c in frames]


def check(mode, info, rx, data):
    active = mode == "dual"
    need(info["mode"] == mode and info["route"] == int(active), "Role")
    need(info["rx"] == rx and len(rx) == info["quiet_clocks"] and info["spi"] & 3 == 1, "Inputs")
    got = info["received"]
    need([r["data"] for r in got] == data and all(r["hcrc_ok"] for r in got), "Readback")
    trailers = [fr.frame_crc(frame_bytes(content(80+k, 4)), "B") for k in range(3)]
    need([r["crc"] for r in got] == trailers, "Received trailer changed")
    status = [True, False, True]
    need([r["crc_ok_host"] for r in got] == status and
         [fr.frame_crc(r["data"], "B") == r["crc"] for r in got] == status and
         [r["crc_ok"] for r in got] == info["verdicts"], "Channel B checksum")
    tx, en = info["tx"], info["enable"]
    need(len(tx) == len(en) == len(rx) and set(tx) == set(en) == {0, 1}, "Pin counts")
    need(tx.index(0) == info["first"] < rx.index(0) and not en[rx.index(0)], "No overlap")
    frames = [content(70+k, 4) for k in range(3)]
    want = sum((expected(c, "A") for c in frames), [])
    pads = [fr.line_bits(frame_bytes(c), "A") for c in frames]
    decoded = judge(tx, "A")
    if active:
        check_pads(tx, en, pads, 4)
        need(decoded == want and info["verdicts"] == status, "Dual transfer failed")
    else:
        trailer = 4*(6 + 10*len(frame_bytes(frames[0])))
        samples = [b for b in pads[0] for _ in range(4)]
        start = info["first"]
        actual = tx[start:start+len(samples)]
        need(actual[:trailer] == samples[:trailer] and actual[trailer:] != samples[trailer:],
             "Expected a failed transmit checksum")
        need(decoded[:19] == want[:19] and decoded[19].endswith("(bad)"), "Control trailer")
    return dict(tx_crc=[line for line in decoded if line.startswith("Frame CRC")],
                rx_chip_crc=info["verdicts"], first_tx=info["first"], tx_sha256=sha256(bytes(tx)).hexdigest(),
                enable_sha256=sha256(bytes(en)).hexdigest())


MODES = {"e1": "e1", "off": "base", "dual": "base"}


def decode(files):
    if not __debug__ or not DUAL:
        raise ValueError("Use the staged E2 library with assertions enabled")
    rx, decoded, data = peer()
    captures = {key: json.loads(raw) for key, raw in files.items()}
    parts = {}
    for mode, ref in MODES.items():
        parts[mode] = dict(tree=PINS[ref], capture_sha256=sha256(files[mode]).hexdigest(),
                           **check(mode, captures[mode], rx, data))
    need(captures["off"] == dict(captures["e1"], mode="off"), "Disabled E2 differs from E1")
    need(len({r["spi"] for r in captures.values()}) == 1, "Host pins changed")
    return dict(clock_ns=25, quiet_clocks=len(rx), peer_start=rx.index(0),
                peer_crc=[line for line in decoded if line.startswith("Frame CRC")],
                peer_sha256=sha256(bytes(rx)).hexdigest(), results=parts)


def samples(folder):
    report = json.loads((folder/"channels.json").read_bytes())
    del report["duration_ns"]  # only the live run can check simulator time
    files = {key: gzip.decompress((folder/"channels"/(key+".json.gz")).read_bytes()) for key in MODES}
    need(report == decode(files), "Capture disagrees with original receipt")
    return report


def review(work):
    durations, files = set(), {}
    for mode, ref in MODES.items():
        check_input(work/ref, ref)
        root = work / ("channel-" + mode)
        src = work/ref/"src"
        log = (root/"log").read_text()
        need(all(str(src / name) in log or str(work/ref/"test/../src"/name) in log for name in
                 ("mimic_core.v", "mimic_crc.v", "mimic_spi.v")), "Compilation inputs")
        result = pins.receipt(root/"result.xml", ["channel_pins.independent_channels"])
        durations.add(result["duration_ns"])
        files[mode] = (root/"capture.json").read_bytes()
    duration, = durations
    return dict(duration_ns=duration, **decode(files))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--samples", action="store_true", help="Decode archived wires only, without simulator logs")
    args = p.parse_args()
    print(json.dumps((samples if args.samples else review)(args.work.resolve()), indent=2))
