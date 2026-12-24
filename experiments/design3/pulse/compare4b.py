# SPDX-License-Identifier: Apache-2.0
"""Read the reference in memory and compare every sample, annotation and error stream."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
REF = "d369219d12dfeaa5d33544c8aad8f9f680310ed1"
EXPECTED = {"fsi": (20,42196,15), "mipi_rffe": (9,123696,6), "iec": (12,2606592,12)}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def get(path):
    return subprocess.check_output(["git","show",REF+":verif/heldout/"+path],cwd=HERE)


def check(work,name):
    script = "runs4b/"+name+"/"
    for file in ["driver.py","test_"+name+".py",name+".pio"]:
        need((work/"verif/heldout"/script/file).read_bytes()==get(script+file),"Changed "+script+file)
    folder = "draw4/checks/"+name+"/"
    repeat = (work/(name+".tsv")).read_bytes()
    need(repeat==get(folder+"replay.tsv"),"Different clocks or cases for "+name)
    rows = [row.split("\t") for row in repeat.decode().splitlines()]
    need(all(len(r)==4 and r[3]=="identical" for r in rows),"Replay data")
    captures = get(folder+"captures.tar.gz")
    saved = {}
    with tarfile.open(fileobj=BytesIO(captures),mode="r:gz") as archive:
        for entry in archive:
            if entry.isdir():
                continue
            path = Path(entry.name)
            need(entry.isfile() and not path.is_absolute() and ".." not in path.parts
                 and path not in saved,"Unexpected reference member")
            saved[path] = archive.extractfile(entry).read()
    root = work/name
    observed = {p.relative_to(root) for p in root.rglob("*") if p.is_file() and p!=root/"capture4"}
    need(observed==set(saved),"Record set "+str(observed^set(saved)))
    for path,data in saved.items():
        need((root/path).read_bytes()==data,"Changed "+name+"/"+str(path))
    tests,total,traces = EXPECTED[name]
    count = sum(p.name!="oe.bin" and p.suffix==".bin" for p in saved)
    need((len(rows),sum(int(r[2]) for r in rows),count)==(tests,total,traces),"Coverage "+name)
    return dict(tests=tests,clocks=total,traces=traces,files=len(saved),
                reference_sha256=sha256(captures).hexdigest(),replay_sha256=sha256(repeat).hexdigest())


if __name__=="__main__":
    results = {name:check(Path(sys.argv[1]),name) for name in EXPECTED}
    print(json.dumps(dict(revision=REF,results=results),indent=2))
