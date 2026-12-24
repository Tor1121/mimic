# SPDX-License-Identifier: Apache-2.0
"""Measure the alternate lookup with the exact image of a stock timed run."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import resource
import shutil
import subprocess
from time import monotonic

from prepare import redirect, require


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        while block := f.read(524288):
            h.update(block)
    return h.hexdigest()


def cpu():
    use = resource.getrusage(resource.RUSAGE_CHILDREN)
    return use.ru_utime + use.ru_stime


def inventory(stock):
    # Some standard cells, in particular the fillers, have no SDF
    # entry. Count each set separately. Primary ports need no lookup.
    modules = set()
    with (stock/"dut.v").open() as net:
        for line in net:
            cell = re.match(r"^\s*(?:sg13cmos5l_\w+|RM_IHPSG13_\w+)\s+(\w+)\s*\(", line)
            if cell:
                name = cell[1]
                require(name not in modules, "Repeated instance")
                modules.add(name)
    cells = set()
    ends = 0
    with (stock/"trial.sdf").open() as sdf:
        for line in sdf:
            txt = line.strip()
            if txt.startswith("(INSTANCE "):
                name = txt.split()[1].removesuffix(")")
                require(name in modules and name not in cells, "Unrecognized SDF cell " + name)
                cells.add(name)
            elif txt.startswith("(INTERCONNECT "):
                for pin in txt.split()[1:3]:
                    if "." in pin:
                        name, port = pin.split(".")
                        require(name in modules and port, "Unrecognized SDF endpoint " + pin)
                        ends += 1
    require(ends > len(cells) >= 1025, "Expected a full flat design")
    return len(modules), len(cells), ends


def run(stock, library, out):
    expected = inventory(stock)
    original = {name: digest(stock/name) for name in ("trial.sdf", "image", "audit.vpi")}
    out.mkdir()
    for name in ("trial.sdf", "audit.vpi"):
        shutil.copyfile(stock/name, out/name)
    image = redirect((stock/"image").read_bytes(), library)
    (out/"image").write_bytes(image)
    del image
    print("Running", stock.name, original["trial.sdf"], flush=True)
    t0, t1 = monotonic(), cpu()
    with (out/"run.log").open("xb") as stdout, (out/"stderr.log").open("xb") as stderr:
        measured = subprocess.run(["vvp", "-M.", "-maudit", "image", "-sdf-verbose"],
                                  cwd=out, stdout=stdout, stderr=stderr)
    elapsed, seconds = monotonic() - t0, cpu() - t1
    (out/"vvp.exit").write_text(f"{measured.returncode}\n")
    with (out/"run.log").open("ab") as log, (out/"stderr.log").open("rb") as err:
        log.write(b"\n")
        shutil.copyfileobj(err, log)
    measured.check_returncode()
    require(all(digest(stock/k) == v for k, v in original.items()), "Changed stock image or inputs")
    for name in ("trial.sdf", "audit.vpi"):
        require(digest(out/name) == original[name], "Changed indexed input")
    require((out/"image").read_bytes() == redirect((stock/"image").read_bytes(), library),
            "Image changed beyond library path")
    sizes = (out/"lookup.tsv").read_text().strip().splitlines()
    require(len(sizes) == 1, "Expected one annotation")
    modules, paths, ports, ac, ap, fc, fp = map(int, sizes[0].split())
    require((modules, paths, ports) == expected and ac == (paths + 4095)//4096
            and ap == (ports + 4095)//4096 and fc == fp == 0, "Unexpected module lookup counts")
    receipt = dict(inputs=original, indexed_library=digest(library), indexed_image=digest(out/"image"),
                   modules=modules, cells=paths, wire_ends=ports, checked_cells=ac, checked_ends=ap,
                   fallbacks=fc+fp, wall_seconds=elapsed, cpu_seconds=seconds,
                   output={k: digest(out/k) for k in ("paths.txt", "run.log", "lookup.tsv", "vvp.exit")})
    (out/"lookup.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("stock", type=Path)
    p.add_argument("library", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    run(args.stock.resolve(), args.library.resolve(), args.out.resolve())
