# SPDX-License-Identifier: Apache-2.0
"""Verify the evidence and embed it in a standalone offline logic viewer."""
import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
import zlib
import json
from pathlib import Path
import re
from decode import decode, simultaneous
from decode_alarm import CAPTURE, decode as read_warning
from decode_panel import display
from decode_turn import read as read_turns, socket_capture

HERE = Path(__file__).resolve().parent


def grants(path):
    first, second, *rest = path.read_text().splitlines()
    trace = {}
    for kind, line, order in [("priority", first, [0, 1]), ("fair", second, [0, 1, 2, 3])]:
        header, data = line.split(" releases ")
        nbits, period, start = re.fullmatch(kind + r" registers (\d+) period (\d+) first (\d+)", header).groups()
        series = [[int(i) for i in token.split("@")] for token in data.split()]
        assert int(period) == 99*len(order) and int(start) == 2 and int(nbits) > 3000
        assert series == [[order[i % len(order)], 99*(i+1)] for i in range(12)]
        trace[kind] = dict(bits=int(nbits), period=int(period), series=series)
    for key, n in [("fresh", 4), ("queued", 5)]:
        series = []
        for _ in range(n):
            step, t, machine = rest.pop(0).split()
            assert step == "finished"
            series.append([int(machine), int(t)])
        assert series == [[i % 4, 100+99*i] for i in range(n)]
        assert rest.pop(0) == f"last grant {series[-2][1]} release {series[-1][1]}"
        trace[key] = series
    assert not rest
    return trace


def maxima(path):
    rows = path.read_text().splitlines()[1:]
    table = {"fresh": [], "duplicate": []}
    assert len(rows) == 8
    for i, row in enumerate(rows):
        machine, case, grant, release, steps = row.split("\t")
        target = i % 4
        duplicate = i >= 4
        cap = 496 if duplicate else 397 if target == 3 else 396
        assert machine == str(target) and case == ("duplicate" if duplicate else "fresh")
        assert int(grant) == cap-99 and int(release) == cap
        series = [[int(n) for n in item.split("@")] for item in steps.split()]
        assert series[::-1] == [[(target-j) % 4, cap-99*j] for j in range(4+duplicate)]
        table[case].append(series)
    return table


def build(path, second, compiled=None):
    data = json.loads(path.read_bytes())
    packets = decode(data)
    three = json.loads(second.read_bytes())
    simultaneous(three)
    assert [r["frame"] for r in data["polls"]] == [2047, 0, 1]
    assert [r["duplicate"] for r in data["polls"]] == [False, True, False]
    pages = grants(HERE.parent / "fair/evidence/c2-cycles.txt")
    pages["bounds"] = maxima(HERE.parent / "fair/evidence/d2-maxima.tsv")
    assert pages["fresh"] == pages["bounds"]["fresh"][3]
    assert pages["queued"] == pages["bounds"]["duplicate"][0]
    pages["warning"] = read_warning(json.loads(CAPTURE.read_bytes()))
    samples = json.loads((HERE.parent / "panel/pins.json").read_bytes())
    panel = display(samples)
    source = (HERE / "viewer.html.in").read_text()
    for unit in ("turn", "alarm"):
        for ext in ("html", "css", "js"):
            marker = f"@@{unit.upper()}_{ext.upper()}@@"
            assert source.count(marker) == 1
            source = source.replace(marker, (HERE / f"{unit}.{ext}").read_text().rstrip())
    live = HERE.parent/"live"
    for part, filename in [("ENGINE","sim.js"),("JS","controls.js"),
                           ("CSS","controls.css"),("HTML","controls.html")]:
        marker = "@@LIVE_" + part + "@@"
        assert source.count(marker) == 1
        source = source.replace(marker, (live/filename).read_text().rstrip())
    for part, file in [("ASSEMBLER_JS","asm/assembler.js"), ("CONNECT_JS","wires/connect.js"),
                       ("BENCH_JS","wires/editor.js"), ("BENCH_CSS","wires/editor.css"),
                       ("BENCH_HTML","wires/editor.html")]:
        token = "@@" + part + "@@"
        assert source.count(token) == 1
        source = source.replace(token, (live/file).read_text().rstrip())
    learned = live.parent/"learn"
    for part, filename in [("TAUGHT_JS","translate.js"), ("TEACH_JS","experiment.js"),
                           ("TEACH_HTML","experiment.html"), ("TEACH_CSS","experiment.css")]:
        token = "@@" + part + "@@"
        assert source.count(token) == 1
        source = source.replace(token, (learned/filename).read_text().rstrip())
    waves = learned/"waveforms"
    for part, filename in [("BUS_JS","bus.js"),("PAIR_JS","scope.js"),
                           ("PAIR_HTML","scope.html"),("PAIR_CSS","scope.css")]:
        token = "@@" + part + "@@"
        assert source.count(token) == 1
        source = source.replace(token, (waves/filename).read_text().rstrip())
    pair = json.loads((waves/"setup.json").read_bytes())
    for port in (waves/"port.py", live/"words.py", live.parents[2]/"src/mimic_spi.v"):
        assert sha256(port.read_bytes()).hexdigest() == pair["inputs"][port.name]
    for key in ("spi", "recorder", "uart"):
        item = pair[key]
        packed = zlib.decompress(b64decode(item["blob"],validate=True))
        assert len(packed) == item["size"] and sha256(packed).hexdigest() == item["sha256"]
        if key=="spi":
            assert packed[:8] == bytes.fromhex("0061736d01000000")
        else:
            assert len(packed) == 16*(396 if key=="recorder" else 130)
    assert source.count("@@PAIR_DATA@@") == 1
    source = source.replace("@@PAIR_DATA@@", json.dumps(pair).replace("<",r"\u003c"))
    scope = HERE.parent/"scope"
    for part, filename in [("JS","live.js"),("UI","controls.js"),
                           ("HTML","controls.html"),("CSS","controls.css")]:
        token = "@@SCOPE_" + part + "@@"
        assert source.count(token) == 1
        source = source.replace(token, (scope/filename).read_text().rstrip())
    setup = json.loads((scope/"setup.json").read_bytes())
    assert set(setup) == {"sender","three","four"}
    for key, count in [("sender",2792),("three",168),("four",301)]:
        item = setup[key]
        raw = zlib.decompress(b64decode(item["data"], validate=True))
        assert sha256(raw).hexdigest() == item["sha256"] and item["clocks"] == count
        assert len(raw) == 16*count and set(raw[4::16]) <= {0,2,12}
        assert set(raw[0::16]) == {8 if key == "sender" else 2}
        assert set(raw[1::16]) == {0} and raw[-12:-10] == b"\x02\x00"
    assert source.count("@@SCOPE_SETUP@@") == 1
    source = source.replace("@@SCOPE_SETUP@@", json.dumps(setup).replace("<",r"\u003c"))
    staged = json.loads((learned/"evidence/fair.json").read_bytes())
    raw = zlib.decompress(b64decode(staged["tape"], validate=True))
    assert sha256(raw).hexdigest() == staged["sha256"] and staged["setup"] == 485
    init = raw[:485*16]
    assert set(init[4::16]) == {0, 2} and init[4:7] == bytes([2,107,1])
    reference = json.loads((learned/"evidence/priority.json").read_bytes())
    assert zlib.decompress(b64decode(reference["tape"]))[:484*16] == init[16:]
    assert source.count("@@TEACH_SETUP@@") == 1
    source = source.replace("@@TEACH_SETUP@@", b64encode(zlib.compress(init,9)).decode())
    marker = "@@WIRE_SOURCE@@"
    assert source.count(marker) == 1
    programs = {stem:(live/"wires"/(stem+".pio")).read_text() for stem in ("send","answer","force")}
    source = source.replace(marker, json.dumps(programs).replace("<",r"\u003c"))
    image = json.loads((compiled or live/"image.json").read_bytes())
    assert image["source"] == json.loads((live.parent/"identity.json").read_bytes())["variants"][image["variant"].lower()]["src"]
    assert image["core"] == sha256((live/"words.py").read_bytes()).hexdigest()
    blob = zlib.decompress(b64decode(image["model"], validate=True))
    assert blob[:8] == bytes.fromhex("0061736d01000000") and sha256(blob).hexdigest() == image["sha256"]
    runs = json.loads((HERE/"roundtrip.json").read_bytes())
    setup, = {zlib.decompress(b64decode(run["tape"]))[:run["setup"]*16] for run in runs}
    assert len(setup) == 2148*16 and sha256(setup).hexdigest() == runs[0]["setup_sha256"]
    image["setup"] = b64encode(zlib.compress(setup,9)).decode("ascii")
    warning = json.loads((live/"warning.json").read_bytes())
    raw = zlib.decompress(b64decode(warning["setup"],validate=True))
    assert len(raw) == warning["size"] == 408*16 and sha256(raw).hexdigest() == warning["sha256"]
    for i,addr in [(warning["fair"],0x6b),(warning["layers"],0x6a)]:
        assert i % 16 == 6 and raw[i-2:i+1] == bytes((2,addr,0))
    image["warning"] = warning
    token = "@@LAB_IMAGE@@"
    assert source.count(token) == 1
    source = source.replace(token, json.dumps(image,separators=(",",":")).replace("<", r"\u003c"))
    turns = read_turns(HERE/"roundtrip.json") + [socket_capture()]
    for token, obj in (("TURNS", turns), ("TRACE", data), ("PACKETS", packets), ("PAGES", pages), ("TRIPLE", three),
                       ("SAMPLES", samples), ("MATRIX", panel)):
        key = "@@" + token + "@@"
        assert source.count(key) == 1
        source = source.replace(key, json.dumps(obj, separators=(",", ":")).replace("<", r"\u003c"))
    ids = re.findall(r'\bid="([a-zA-Z][a-zA-Z0-9_-]*)"', source)
    assert len(ids) == len(set(ids)), "Repeated element ID"
    assert not re.search(r"@@[A-Z_]+@@", source), "Unexpanded viewer field"
    return source


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Keep assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace", type=Path)
    p.add_argument("three", type=Path)
    p.add_argument("html", type=Path)
    p.add_argument("--image", type=Path, help="Use a freshly compiled image")
    a = p.parse_args()
    out = build(a.trace, a.three, a.image)
    a.html.write_text(out)
