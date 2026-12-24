# SPDX-License-Identifier: Apache-2.0
"""Join exact C2 and D2 output samples and validate the replay counts."""
import argparse
from base64 import b64decode
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from zlib import decompress

HERE = Path(__file__).resolve().parent


def collect(dirs):
    ids = json.loads((HERE.parent/"identity.json").read_bytes())["variants"]
    answer = dict(hz=48_000_000, variants={}, samples=[])
    cases = set()
    for variant, folder in zip(("c2", "d2"), dirs, strict=True):
        lines = (folder/"alarm.tsv").read_text().splitlines()
        wanted = {f"test_warning[{layer}-{fair}]" for layer, fair in product((False, True), repeat=2)}
        for line in lines:
            path, chips, clocks, verdict = line.split("\t")
            assert (int(chips), int(clocks), verdict) == (2, 5816, "identical")
            name, case = path.rsplit("::", 1)
            assert Path(name).name == "check_alarm.py"
            wanted.remove(case)
            cases.add(case)
        assert not wanted
        captures = []
        for fair, layers in product((False, True), repeat=2):
            doc = json.loads((folder/f"{int(fair)}{int(layers)}.json").read_bytes())
            assert doc["fair"] is fair and doc["layers"] is layers and doc["setup"] == 408 and doc["n"] == 2500
            signal = decompress(b64decode(doc["tape"], validate=True))
            assert len(signal) == 7500 and sha256(signal).hexdigest() == doc["sha256"]
            captures.append(doc)
        if answer["samples"]:
            assert captures == answer["samples"]
        answer["samples"] = captures
        answer["variants"][variant] = dict(src=ids[variant]["src"], cases=len(cases),
                                          chips=8, clocks=8*(408+2500))
    return answer


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep assertions on")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("c2", type=Path)
    parser.add_argument("d2", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    with args.out.open("x") as f:
        json.dump(collect((args.c2, args.d2)), f, indent=2)
        f.write("\n")
