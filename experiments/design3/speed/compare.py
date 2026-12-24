# SPDX-License-Identifier: Apache-2.0
"""Send the same two transitions through differently delayed, parallel chains."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from prepare import redirect, require

ROOT = Path(__file__).resolve().parents[3]
MEMBERS = ("run.log", "stderr.log", "paths.txt")
EDGE = re.compile(r"^EDGE (\d+) ([01]) (\d+)$", re.M)


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def inputs(count):
    inv = """\x60timescale 1ps/1ps
module inv(input A, output B);
    assign B = ~A;
    specify
        (A => B) = (101, 103);
    endspecify
endmodule
module pairs(input a);
"""
    out = ["module tb;", "    reg a = 0;", "    pairs user_project(a);"]
    links, bodies, limits = [], [], {}
    for i in range(count):
        # Make declaration, lexicographic lookup and SDF order disagree.
        uid = f"unit{i}"
        other = f"unit{2*count-1-i}"
        inv += f"    wire m{i}, t{i}; inv {uid}(a, m{i}); inv {other}(m{i}, t{i});\n"
        out.append(f'    always @(user_project.t{i}) if ($time >= 1000) '
                   f'$display("EDGE {i} %b %0d", user_project.t{i}, $time);')
        pr, pf = 1 + i % 13, 1 + i % 11
        wr, wf = 5 + i % 5, 4 + i % 7
        qr, qf = 2 + i % 23, 3 + i % 19
        def arc(n):
            return f"({n}:{n+1}:{n+2})"
        links.insert(i//2, f"(INTERCONNECT {uid}.B {other}.A {arc(wr)} {arc(wf)})")
        for name, up, down in ((other, qr, qf), (uid, pr, pf)):
            bodies.append(f'(CELL (CELLTYPE "inv") (INSTANCE {name})\n'
                          f' (DELAY (ABSOLUTE (IOPATH A B {arc(up)} {arc(down)}))))')
        limits[i, 1] = 1000 + pf + wf + qr
        limits[i, 0] = 2000 + pr + wr + qf
    inv += "endmodule\n"
    out += ['    initial begin #1000; a = 1; #1000; a = 0; #1000; $finish; end',
            'endmodule', 'module annotate;', '    initial begin',
            '        $sdf_annotate("trial.sdf", tb.user_project);', '        $audit();',
            '    end', 'endmodule', '']
    sdf = ['(DELAYFILE', '(SDFVERSION "3.0")', '(DESIGN "pairs")', '(DIVIDER .)', '(TIMESCALE 1ps)',
           '(CELL (CELLTYPE "pairs") (INSTANCE )', '(DELAY (ABSOLUTE', *links, ')))', *bodies, ')', '']
    return inv + "\n".join(out), "\n".join(sdf), limits


def simulate(work, image, lib, data):
    work.mkdir()
    (work / "trial.sdf").write_text(data)
    (work / "image").write_bytes(redirect(image, lib) if lib else image)
    with (work / "run.log").open("wb") as out, (work / "stderr.log").open("wb") as err:
        subprocess.run(["vvp", "-M..", "-maudit", "image", "-sdf-verbose"], cwd=work,
                       stdout=out, stderr=err, check=True)
    log = (work / "run.log").read_text()
    require("WARNING" not in log and "ERROR" not in log and
            not (work / "stderr.log").stat().st_size, "Unexpected diagnostic")
    return [(int(i), int(v), int(t)) for i, v, t in EDGE.findall(log)]


def verify(tape, required):
    require(len(tape) == len(required), "Unexpected transition count")
    require({(i, v): t for i, v, t in tape} == required, "Wrong transitions or times")


def test(work, n, when, control, plugin):
    src, data, limits = inputs(n)
    required = {k: v + (6 if when == "max" else 0) for k, v in limits.items()}
    work.mkdir()
    (work / "test.v").write_text(src)
    subprocess.run(["iverilog-vpi", ROOT / "flow/sdf/audit.c"], cwd=work, check=True)
    subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect", "-T"+when, "-o", "base",
                    "-s", "tb", "-s", "annotate", "test.v"], cwd=work, check=True)
    image = (work / "base").read_bytes()
    hashes = []
    for name, lib in (("stock", None), ("rebuilt", control), ("indexed", plugin)):
        folder = work / name
        verify(simulate(folder, image, lib, data), required)
        log = (folder / "run.log").read_text()
        require(log.count("Created a vpiInterModPath") == n, "Missing wire")
        require(len((folder / "paths.txt").read_text().splitlines()) == n * 2, "Missing path")
        hashes.append({key: digest(folder / key) for key in MEMBERS})
    require(hashes[0] == hashes[1] == hashes[2], "Changed simulator output")
    stats = [int(s) for s in (work / "indexed/lookup.tsv").read_text().split()]
    require(stats[:3] == [2*n]*3 and stats[-2:] == [0, 0], "Unexpected lookup counts")
    require(stats[3:5] == ([2*n, 2*n] if 2*n <= 1024 else [1, 1]), "Missing audit")
    # Replace a delay on the first wire in just this negative control.
    altered, edits = re.subn(r"(\(INTERCONNECT \S+ \S+ )\([^)]+\)", r"\g<1>(70:80:90)", data, count=1)
    require(edits == 1, "No wire selected")
    damaged = simulate(work / "changed", image, plugin, altered)
    require(len(set(damaged) - set((a,b,c) for (a,b),c in required.items())) == 1, "No changed event")
    try:
        verify(damaged, required)
    except ValueError as error:
        require("Wrong transitions" in str(error), "Wrong failure")
    else:
        raise AssertionError("Changed delay survived")
    return {"corner": when, "chains": n, "transitions": len(limits), "reference": hashes[0],
            "counts": stats, "changed_wire": "rejected"}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("control", type=Path)
    p.add_argument("plugin", type=Path)
    p.add_argument("--sizes", nargs="+", type=int, default=[4, 521])
    args = p.parse_args()
    args.out.mkdir()
    records = []
    for size in args.sizes:
        for corner in ("min", "max"):
            result = test(args.out / f"{size}-{corner}", size, corner, args.control, args.plugin)
            records.append(result)
            print(size, corner, "passed", flush=True)
    (args.out / "result.json").write_text(json.dumps(records, indent=2) + "\n")
