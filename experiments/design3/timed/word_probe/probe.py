# SPDX-License-Identifier: Apache-2.0
"""Measure the vector SRAM output path in an independent simulator control."""
from argparse import ArgumentParser
from decimal import Decimal
from gzip import decompress
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
MASTER = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
NOTICE = (b"sorry: multi-bit module path delays are currently not fully supported.\n"
          b"     : using the LSB delay for all bits.\n")
PATTERN = (0x0000, 0x0001, 0xfffe, 0xffff)
WORDS = [v for pair in product(PATTERN, repeat=2) for v in pair]
ARC = re.compile(r"^    \(IOPATH A_CLK A_DOUT\[(\d+)\] \(([\d.:]+)\) \(([\d.:]+)\)\)$", re.M)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def original(raw, corner):
    require(corner in ("fast", "slow"), "Expected an SDF corner")
    text = raw.decode()
    require(text.count('(TIMESCALE 1ns)') == 1 and text.count(f'(CELLTYPE "{MASTER}")') == 1,
            "Wrong memory or timescale")
    cells = text.split(f'(CELLTYPE "{MASTER}")')[1].split("\n )", 1)[0]
    arcs = ARC.findall(cells)
    require(len(arcs) == text.count("IOPATH A_CLK A_DOUT") == 16 and
            sorted(int(i) for i, _, _ in arcs) == list(range(16)), "Need all 16 output arcs")

    def number(field):
        triplet = field.split(":")
        require(len(triplet) == 3 and
                all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", x) for x in triplet),
                "Expected delay triplet")
        value = Decimal(triplet[0 if corner == "fast" else 2])*1000
        require(value == int(value) and 0 < value < 10000, "Expected delay in whole ps")
        return int(value)
    return {int(i): (number(rise), number(fall)) for i, rise, fall in arcs}


def values(arcs, corner):
    upper = corner == "slow"
    bound = max if upper else min
    pair = tuple(bound(column) for column in zip(*arcs.values()))
    # The supplied memory model has 10 ps precision.
    outer = ((bound(pair) + (9 if upper else 0))//10)*10
    return pair, outer


def outside(arcs, corner, delay):
    vals = [v for pair in arcs.values() for v in pair]
    return delay >= max(vals) if corner == "slow" else delay <= min(vals)


def emit(pair):
    rise, fall = [f"{x / 1000:.3f}" for x in pair]
    return f"""(DELAYFILE
 (SDFVERSION "3.0")
 (DESIGN "{MASTER}")
 (DIVIDER .)
 (TIMESCALE 1ns)
 (CELL
  (CELLTYPE "{MASTER}")
  (INSTANCE)
  (DELAY
   (ABSOLUTE
    (IOPATH A_CLK A_DOUT ({rise}) ({fall}))
   )
  )
 )
)
"""


def collect(log):
    rows = {}
    lines = log.splitlines()
    require(lines and lines[-1] == f"READS {len(WORDS)}", "No completion\n"+log[-500:])
    for line in lines[:-1]:
        m = re.fullmatch(r"CHANGE (\d+) ([0-9a-f]{4}) (\d+)", line)
        require(m, "Unknown diagnostic "+line)
        index = int(m[1])
        require(0 <= index < len(WORDS) and WORDS[index] == int(m[2], 16) and
                index not in rows, "Unexpected intermediate word "+line)
        rows[index] = int(m[3])
    require(set(rows) == {i for i, v in enumerate(WORDS) if not i or WORDS[i-1] != v},
            "Missing or extra read transitions")
    return rows


def simulate(folder, exe, pair):
    folder.mkdir()
    (folder/"pattern.hex").write_text("".join(f"{v:04x}\n" for v in WORDS))
    (folder/"read.sdf").write_text(emit(pair))
    sim = subprocess.run(["vvp", exe], cwd=folder, capture_output=True)
    (folder/"read.log").write_bytes(sim.stdout)
    (folder/"stderr.log").write_bytes(sim.stderr)
    require(sim.returncode == 0, "Simulator failed\n"+sim.stdout.decode()[-400:])
    n = sim.stderr.count(NOTICE)
    require(sim.stderr == NOTICE*n, "Unrecognized diagnostic\n"+sim.stderr.decode()[:256])
    return collect(sim.stdout.decode()), n


def transitions(row, arcs):
    errors, mismatch, cases = [], 0, {}
    for idx, ps in sorted(row.items()):
        if not idx:  # Ignore the initial X-to-known response in timing comparisons.
            continue
        a, b = WORDS[idx-1:idx+1]
        key = f"{a&1}{b&1}"
        if key in cases:
            require(cases[key] == ps, "Inconsistent output time")
        cases[key] = ps
        for bit, (rise, fall) in arcs.items():
            if (a^b) >> bit & 1:
                actual = rise if b >> bit & 1 else fall
                errors.append(ps-actual)
                mismatch += int((b >> bit & 1) != (1-(a&1)))
    require(set(cases) == {"00", "01", "10", "11"}, "Missing LSB transition")
    return dict(delay_by_lsb_ps=cases, changed_bits=len(errors),
                other_direction_bits=mismatch, min_difference_ps=min(errors),
                max_difference_ps=max(errors), changes=len(row)-1)


def run(sdf, corner, folder, model):
    folder.mkdir()
    raw = sdf.read_bytes()
    if raw.startswith(b"\x1f\x8b"):
        raw = decompress(raw)
    arcs = original(raw, corner)
    pair, outer = values(arcs, corner)
    pdk = [model/"RM_IHPSG13_1P_core_behavioral_bm_bist.v", model/f"{MASTER}.v"]
    require("\x60timescale 1ns/10ps" in pdk[1].read_text(), "Expected 10 ps SRAM model grid")
    exe = folder/"sim"
    mode = "-Tmax" if corner == "slow" else "-Tmin"
    with (folder/"compile.log").open("xb") as stream:
        subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect", mode,
                        "-s", "words", "-o", exe, *pdk, HERE/"word.sv"],
                       cwd=folder, stdout=stream, stderr=stream, check=True)
    measured, notices = simulate(folder/"original", exe, pair)
    guarded, warnings = simulate(folder/"outer", exe, (outer, outer))
    record = transitions(measured, arcs)
    control = transitions(guarded, arcs)
    require(set(guarded.values()) == {outer} and not warnings and outside(arcs, corner, outer),
            "One direction exceeds the conservative bound")
    require(not outside(arcs, corner, outer+(-10 if corner == "slow" else 10)),
            "One step inwards should fail")
    require(all(abs(v - pair[int(key[0])]) <= 5 for key, v in record["delay_by_lsb_ps"].items()),
            "Different simulator transition rule")
    directions = len(set(record["delay_by_lsb_ps"].values()))
    require(notices == (record["other_direction_bits"] if directions > 1 else 0),
            "Different number of vector delay notices")
    return dict(corner=corner, sdf_sha256=sha256(raw).hexdigest(),
                models={p.name:sha256(p.read_bytes()).hexdigest() for p in pdk},
                reads=len(WORDS), rise_fall_input_ps=pair, notice_count=notices,
                vector=record, outer_ps=outer, uniform=control)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("sdf", type=Path)
    p.add_argument("corner", choices=("slow", "fast"))
    p.add_argument("out", type=Path)
    p.add_argument("--models", type=Path)
    args = p.parse_args()
    model = args.models or Path(os.environ["PDK_ROOT"])/"ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/verilog"
    result = run(args.sdf, args.corner, args.out.resolve(), model.resolve())
    print(json.dumps(result, sort_keys=True, indent=2))
