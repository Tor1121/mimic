# SPDX-License-Identifier: Apache-2.0
"""Reset-to-release witnesses of both bounds for each possible requester."""
from pathlib import Path
import argparse
import re
import subprocess


def check(folder, machine, duplicate):
    lead = machine if duplicate else (machine+1) % 4
    raw = subprocess.check_output(["vvp", "maximum", f"+first={lead}"] + (["+duplicate"] if duplicate else []),
                                  cwd=folder, text=True)
    events = [(int(t),int(sm)) for t,sm in re.findall(r"^finished (\d+) (\d+)$",raw,re.M)]
    n = 5 if duplicate else 4
    cap = 496 if duplicate else 397 if machine == 3 else 396
    expected = [(cap-99*(n-1-i), (lead+i)%4) for i in range(n)]
    if events != expected or events[-1][1] != machine:
        raise ValueError((machine, duplicate, expected, events))
    if re.findall(r"^last grant (\d+) release (\d+)$",raw,re.M) != [(str(cap-99),str(cap))]:
        raise ValueError(raw)
    print(machine,"duplicate" if duplicate else "fresh",cap-99,cap,
          " ".join(f"{m}@{t}" for t,m in events),sep="\t",flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("folder", type=Path)
    a = p.parse_args()
    a.folder.mkdir()
    src = a.chip.resolve()/"src"
    files = [src/f"mimic_{n}.v" for n in "core sm fifo cfg seq crc mrx store".split()]
    subprocess.run(["iverilog","-g2012","-I",src,"-s","limit","-o","maximum",
                    Path(__file__).resolve().with_name("limit.sv"),*files],cwd=a.folder,check=True)
    print("machine\tcase\tgrant\trelease\tcompleted machines and clocks",flush=True)
    for duplicate in (False,True):
        for i in range(4):
            check(a.folder,i,duplicate)
