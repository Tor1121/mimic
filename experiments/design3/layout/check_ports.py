# SPDX-License-Identifier: Apache-2.0
"""Package connectivity and close negative controls for the precheck review."""
from gzip import compress, decompress
from hashlib import sha256

import pytest

from check_pilot import example, mf, write
import pilot
import ports
from restore import load


def signals():
    pins, nets = [], []
    for bus, width, direction in (("ui_in", 8, "INPUT"), ("uio_in", 8, "INPUT"),
                                  ("uo_out", 8, "OUTPUT"), ("uio_out", 8, "OUTPUT"),
                                  ("uio_oe", 8, "OUTPUT"), ("clk", 1, "INPUT"),
                                  ("rst_n", 1, "INPUT"), ("ena", 1, "INPUT"),
                                  ("VGND", 1, "INOUT"), ("VPWR", 1, "INOUT")):
        for i in range(width):
            name = f"{bus}[{i}]" if width==8 else bus
            pins.append(f"- {name} + NET {name} + DIRECTION {direction} + USE SIGNAL ;")
            if direction != "INOUT":
                cells = "" if name=="ena" else " ( driver A )"
                nets.append(f"- {name} ( PIN {name} ){cells} + USE SIGNAL ;")
    return ("\nPINS 45 ;\n"+"\n".join(pins)+"\nEND PINS\nNETS 43 ;\n"+
            "\n".join(nets)+"\nEND NETS\n").encode()


def metrics(data):
    return dict(def_sha256=sha256(data).hexdigest(), open=0, disconnected=1)


def test_unused():
    data = signals()
    doc = ports.check(data, metrics(data))
    assert doc["unused"]==["ena"] and doc["connected_signals"]==42 and doc["pins"]==45
    for change in (dict(def_sha256="a"*64), dict(open=1), dict(disconnected=2), dict(disconnected=0)):
        with pytest.raises(ValueError):
            ports.check(data, metrics(data) | change)


@pytest.mark.parametrize("old,new", [
    ("PIN ena )", "PIN ena ) ( other A )"),
    ("PIN ena ) + USE SIGNAL", "PIN ena ) + USE SIGNAL + ROUTED Metal4"),
    ("PIN clk ) ( driver A )", "PIN clk )"),
    ("PIN rst_n", "PIN ena"),
    ("PIN uio_in[4]", "PIN same_size"),
    ("- clk ( PIN", "- rst_n ( PIN"),
    ("NET ui_in[4]", "NET ui_in[5]"),
    ("NET ena + DIRECTION INPUT", "NET ena + DIRECTION OUTPUT"),
    ("PINS 45 ;", "PINS 44 ;"),
    ("NETS 43 ;", "NETS 44 ;"),
])
def test_def_rejections(old, new):
    data = signals()
    assert data.count(old.encode()) == 1
    changed = data.replace(old.encode(), new.encode())
    with pytest.raises(ValueError):
        ports.check(changed, metrics(changed))


def test_count_alone_is_insufficient():
    # Preserve exactly one unused input, substituting reset.
    data = signals().replace(b"( PIN ena )", b"( PIN ena ) ( driver A )")
    data = data.replace(b"( PIN rst_n ) ( driver A )", b"( PIN rst_n )")
    with pytest.raises(ValueError, match="unused package signal"):
        ports.check(data, metrics(data))


def test_pilot_unused(tmp_path):
    verified, physical, pre = example(tmp_path)
    capture = physical/"checked.def.gz"
    data = decompress(capture.read_bytes()).replace(b"END DESIGN", signals()+b"END DESIGN")
    capture.write_bytes(compress(data, mtime=0))
    design = tmp_path/"trial.def"
    design.write_bytes(data)
    record = load(verified)
    review = mf.inspect(mf.ORIGINAL, design, physical/"feedback.txt", 12)
    record["power"]["overlap_review"] = review
    record["timing"].update(metrics(data))
    checksum = record["timing"]["def_sha256"]
    record["verified_sha256"]["def"] = checksum
    rules = physical/"rules.json"
    write(rules, dict(load(rules), def_sha256=checksum))
    for path in (verified, physical/"verified.json", pre/"verified.json"):
        write(path, record)
    doc = ports.inspect(capture, record["timing"])
    write(physical/"ports.json", doc)
    result = pilot.pilot(verified, physical.parents[1], pre.parents[1])
    assert result["unused"]==["ena"] and len(result["precheck"])==10
    write(physical/"ports.json", dict(doc, unused=["clk"]))
    with pytest.raises(ValueError, match="Different package pins"):
        pilot.pilot(verified, physical.parents[1], pre.parents[1])
