# SPDX-License-Identifier: Apache-2.0
"""Check structural identity with proven C2 cuts and test execution by uncut E1."""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from extract import HERE, cut, file_hashes, identify, require
from prove import CHECK_FILES
from release import CASES, RECORD, tape
from review import proof
from transfer import stage


def canonical(m):
    """Walk backwards in port order, giving each cell one index before visiting its inputs."""
    require(set(m) == {"ports", "netnames", "cells"}, "Unexpected module contents")
    ports, cells = m["ports"], m["cells"]
    require(m["netnames"] == {k:dict(bits=p["bits"], hide_name=0) for k,p in ports.items()},
            "Hidden nets or initialization")
    source = {}
    for name, port in ports.items():
        require(set(port) == {"bits", "direction"} and port["direction"] in ("input", "output"),
                "Unsupported cut port")
        if port["direction"] == "input":
            for i, bit in enumerate(port["bits"]):
                require(type(bit) is int and bit not in source, "Aliased external input")
                source[bit] = ("port", name, i)
    for key, c in cells.items():
        require(set(c) == {"hide_name", "type", "attributes", "parameters",
                           "port_directions", "connections"}, "Unknown cell property")
        require(c["connections"].keys() == c["port_directions"].keys(), "Unconnected port")
        for pin, direction in c["port_directions"].items():
            require(direction in ("input", "output"), "Bidirectional primitive")
            if direction == "output":
                for i, bit in enumerate(c["connections"][pin]):
                    require(type(bit) is int and bit not in source, "Multiple drivers")
                    source[bit] = ("cell", key, pin, i)

    ids, nodes = {}, []

    def visit(bit):
        if type(bit) is str:
            require(bit in ("0", "1"), "Undetermined constant")
            return ("constant", bit)
        require(type(bit) is int and bit in source, "Missing driver")
        if source[bit][0] == "port":
            return source[bit]
        _, key, pin, pos = source[bit]
        if key not in ids:
            # Register before descent to represent all feedback and sharing.
            index = ids[key] = len(nodes)
            nodes.append(None)
            c = cells[key]
            attrs = {k:v for k,v in c["attributes"].items() if k != "src"}
            links = {}
            for k,bits in sorted(c["connections"].items()):
                direction = c["port_directions"][k]
                links[k] = (direction, len(bits), [visit(x) for x in bits] if direction == "input" else [])
            nodes[index] = (c["type"], c["parameters"], attrs, links)
        return ("cell", ids[key], pin, pos)

    terminals = {name:(p["direction"], [visit(x) for x in p["bits"]])
                 for name,p in sorted(ports.items())}
    require(len(nodes) == len(cells) and all(nodes), "Orphaned cell")
    return json.dumps([terminals, nodes], sort_keys=True, separators=(",", ":")).encode()


def controls(original, reference):
    # A full renaming is a positive control. Location strings and synthesis
    # names do not encode any signal. All bit indices and polarities do.
    m = deepcopy(original)
    m["cells"] = {str(i):c for i,c in enumerate(reversed(list(m["cells"].values())))}
    for c in m["cells"].values():
        c["attributes"]["src"] = "renamed"
    require(canonical(m) == reference, "Affected by cell names")

    def edit_port(m, name, func):
        bits = m["ports"][name]["bits"]
        func(bits)
        m["netnames"][name]["bits"] = bits.copy()

    def swap(bits):
        bits[0], bits[32] = bits[32], bits[0]

    rejected = []
    for fault in ("priority", "reset", "bypass", "alias"):
        m = deepcopy(original)
        if fault == "priority":
            edit_port(m, "pins_mask", swap)
        elif fault == "reset":
            q = m["ports"]["raw_oe"]["bits"][0]
            cell, = [c for c in m["cells"].values() if q in c["connections"].get("Q", ())]
            require(cell["type"] == "$adff", "Wrong register")
            p = cell["parameters"]
            x = p["ARST_POLARITY"]
            p["ARST_POLARITY"] = x[:-1] + str(1-int(x[-1]))
        elif fault == "bypass":
            raw = m["ports"]["raw_out"]["bits"][0]
            edit_port(m, "uio_out", lambda b:b.__setitem__(0, raw))
        else:
            edit_port(m, "dirs_val", lambda b:b.__setitem__(1, b[0]))
        try:
            same = canonical(m) == reference
        except ValueError as exc:
            require(fault == "alias" and str(exc) == "Aliased external input", str(exc))
            same = False
        require(not same, f"Missed graph change {fault}")
        rejected.append(fault)
    return rejected


def network(chip, work, out, tag, latch):
    src = chip / "src"
    package, = src.glob("tt_um_*.v")
    script = (work / "read.ys").read_text()
    require((("-DMIMIC_IHP_CELLS" in script) == latch) and
            all(str(p) in script for p in [src / "mimic_sm.v", src / "mimic_core.v",
                                           src / "mimic_cfg.v", package]), "Wrong elaboration")
    require("Found and reported 0 problems." in (work / "read.log").read_text(), "Broken hierarchy")
    recomputed = out / (tag + ".json")
    width = cut(work / "raw.json", recomputed, package.stem, latch, False)
    require(width == 96 and recomputed.read_bytes() == (work / "pad.json").read_bytes(),
            "Different cut from original elaboration")
    return json.loads(recomputed.read_bytes())["modules"]["pad_dut"]


def compare(c2, e1, full, out, storage):
    latch = storage == "latch"
    a = network(c2, full / storage / "clean", out, "base-" + storage, latch)
    b = network(e1, out / storage, out, "target-" + storage, latch)
    reference = canonical(a)
    require(canonical(b) == reference, f"Different {storage} writer cones")
    kinds = Counter(cell["type"] for cell in b["cells"].values())
    return dict(ports=len(b["ports"]), cells=len(b["cells"]), ff=kinds["$adff"],
                latches=kinds["$dlatch"], canonical_sha256=sha256(reference).hexdigest(),
                rejected=controls(b, reference))


def execute(e1, core, out):
    """Use exact C2 traffic in the four combinations of E1 bits six and seven."""
    sys.path.insert(0, str(e1 / "sw"))
    from mimic import regs as r

    require((r.PIO_COMPAT, r.PIO_COMPAT_MEASURED_LSB, r.PIO_COMPAT_V0_LSB,
             r.PIO_COMPAT_WMASK) == (0x6a, 6, 7, 0xdf), "Different compatibility register")
    sim = e1 / "verif/replay/obj_dir/Vreplay_top"

    def run(buf, wrong=None):
        result = subprocess.run([sim], input=buf, stdout=subprocess.PIPE, cwd=out)
        if wrong is None:
            message = f"{len(buf)//RECORD.size} clocks identical\n"
        else:
            levels, oe = ("000e/33", "000f/32", "0096/33", "000f/c9")[wrong].split("/")
            message = (f"clock 235: the Verilog drives 0x{levels} (enables 0x{oe}), "
                       "the model drove 0x000f (0x33)\n")
        require(result.returncode == int(wrong is not None) and result.stdout == message.encode(),
                f"Unexpected replay result {result.stdout!r}")

    tags = {k:None for k in CASES}
    tags.update({f"fail-sm{i}":i for i in range(4)})
    hashes = {}
    for mode in (0, 64, 128, 192):
        # A separate read validates the selected bits, including masking
        # the reserved bit. The original eleven tapes keep their length.
        probe = RECORD.pack(0, 0, 2, 0x6a, mode | 33, 0, 0) + bytes(RECORD.size*2)
        run(probe + RECORD.pack(0, 0, 12, 0x6a, mode | 1, 0, 0))
        digest = sha256()
        for tag, wrong in tags.items():
            original = (core / (tag + ".bus")).read_bytes()
            expected = tape(tag if wrong is None else "together", wrong)[0]
            require(original == expected and len(original) == 246*RECORD.size, "C2 tape changed")
            records = list(RECORD.iter_unpack(original))
            require([i for i,r in enumerate(records) if r[2:4] == (2,0x6a)] == [0] and
                    records[0][4] == int(tag != "off"), "Wrong option write")
            packet = original[:6] + bytes([original[6] | mode]) + original[7:]
            run(packet, wrong)
            digest.update(packet)
        hashes[str(mode)] = digest.hexdigest()
    return dict(clocks_per_tape=246, clean_per_mode=7, changed_per_mode=4, first_wrong=235,
                readback_clocks_per_mode=4, tapes_in_order=list(tags), sha256_by_flags=hashes)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("c2", "e1", "proof", "core", "prepared"):
        p.add_argument(k, type=lambda value:Path(value).resolve(strict=True))
    args = p.parse_args()
    variant, source = identify(args.c2 / "src")
    require(variant == "c2", "Expected C2 evidence")
    target = stage(args.e1)
    verified = dict(variant=variant, source=source, files=file_hashes(HERE / f for f in CHECK_FILES),
                    proof=proof(args.proof, variant, source, args.c2 / "src"))
    require(verified == json.loads((HERE / "proof-c2.json").read_bytes()), "C2 proof changed")
    records = execute(args.e1, args.core, args.prepared)
    print("44 core tapes and four compatibility reads passed", file=sys.stderr, flush=True)
    matches = {}
    for key in ("ff", "latch"):
        matches[key] = compare(args.c2, args.e1, args.proof, args.prepared, key)
        print(key, "matched", file=sys.stderr, flush=True)
    require(stage(args.e1) == target and identify(args.c2 / "src") == (variant,source),
            "Staged sources changed")
    print(json.dumps(dict(c2=source, e1=target, cones=matches, core=records), indent=2))


if __name__ == "__main__":
    main()
