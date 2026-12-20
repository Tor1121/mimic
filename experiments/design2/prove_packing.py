"""Compare packed and ordinary queues even while both other new features run."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import combine
import guided
import packing
from prepare import REPO, git
from prove_legacy import binary, cut, extract, port, run, split
import routed


def connect(work):
    """Pair all shared state, including the two new controls and receiver phase."""
    old, a, names = cut(work / "two.json")
    new, b, aliases = cut(work / "three.json")
    by_name = {name: bit for bit in b for name in aliases[bit]}
    pairs = {}
    for q in a:
        bit, = {by_name[name] for name in names[q] if name in by_name}
        assert a[q][1:] == b[bit][1:] and a[q][1] is not None
        pairs[q] = bit
    assert len(set(pairs.values())) == len(pairs) == 5418
    extra = new["netnames"]["pack_rx"]["bits"]
    assert len(extra) == 4 and set(extra) == b.keys() - set(pairs.values())
    assert all(b[q][1:] == ("0", 1) for q in extra)
    assert split(old, a, list(pairs)) == split(new, b, list(pairs.values()))
    assert old["ports"].keys() == new["ports"].keys()
    ports, compare, left, right = [], [], [], []
    for name, spec in old["ports"].items():
        size = len(spec["bits"])
        assert new["ports"][name]["direction"] == spec["direction"]
        assert len(new["ports"][name]["bits"]) == size
        if spec["direction"] == "input":
            ports.append(f"input [{size - 1}:0] {name}")
            left.append(f".{name}({name})")
            right.append(f".{name}({name})")
        else:
            assert spec["direction"] == "output"
            ports.extend(f"output [{size - 1}:0] {i}_{name}" for i in ("a", "b"))
            left.append(f".{name}(a_{name})")
            right.append(f".{name}(b_{name})")
            compare.append(f"(a_{name} == b_{name})")
    # Start with packing off. Leave the complete state of the other two
    # features free, including an address match or a frame in progress.
    port(new, "mode", "input", extra)
    port(new, "mode_d", "output", [b[q][0] for q in extra])
    right += [".mode(4'd0)", ".mode_d(mode_d)"]
    for name in ("bus_addr", "bus_we", "bus_wdata"):
        port(new, "tap_" + name, "output", new["netnames"][name]["bits"])
        right.append(f".tap_{name}({name})")
    (work / "pair.json").write_text(json.dumps({"modules": {"two": old, "three": new}}))
    ports.extend(["output same", "output inactive", "output control", "output witness"])
    return f"""
module check({", ".join(ports)});
wire [3:0] mode_d;
wire [6:0] bus_addr;
wire bus_we;
wire [31:0] bus_wdata;
two a({", ".join(left)});
three b({", ".join(right)});

// Check the actual write, including any retry delayed by the store.
wire select_mode = bus_we && bus_addr == 7'h65 && bus_wdata[31:4] == 0;
wire [3:0] expect_mode = select_mode ? bus_wdata[3:0] : 0;
assign control = mode_d == expect_mode &&
                 (mode_d == 0 || (h_addr == 7'h65 && h_wdata == mode_d));
assign same = (mode_d == 0) && {" && ".join(compare)};
assign inactive = rst_n && expect_mode == 0;
assign witness = rst_n && h_we && !h_re && h_addr == 7'h65 && h_wdata == 1 &&
                 past == {binary([a[q][1] for q in pairs])};
endmodule
"""


def check(work):
    with patch.dict(os.environ, GIT_INDEX_FILE=str(work / "index")):
        git(REPO, "read-tree", combine.BASE)
        combine.stage(REPO)
        guided.route(REPO)
        first = routed.route(REPO)
        second = packing.add_queues(REPO)
    extract(work, "two", first)
    extract(work, "three", second)
    (work / "compare.v").write_text(connect(work))
    for fill in ("zero", "one"):
        run(work, f"""
            read_json pair.json
            read_verilog compare.v
            hierarchy -check -top check
            proc
            flatten
            check -assert
            setundef -{fill}
            opt -full
            sat -prove control 1 -verify
            sat -set witness 1 -prove same 1 -falsify
            sat -prove inactive 0 -falsify
            sat -set inactive 1 -prove same 1 -verify
        """)
        print(first, second, fill, "5418 shared bits, four packing bits and control passed", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    with TemporaryDirectory() as temp:
        check(Path(temp))
