# SPDX-License-Identifier: Apache-2.0
"""Reopen the 46% preliminary routing comparison, including all three corners."""
from argparse import ArgumentParser
from gzip import compress, decompress
import json
from pathlib import Path
from zipfile import ZipFile

import before_repair as b
from control import require

PAIR = b.HERE / "evidence/rc1-46.json"
RAW = PAIR.with_suffix(".json.gz")
STAMP = "799f63d7491bbb475c70aca924ab57884626b54a95ecc20d5ded50a1aa53fd0e"
KIT = "e73adb4045731ddec21634146d536380057f6a26"
ROOT = "/home/runner/work/mimic/mimic"
DESIGNS = {
    "candidate_A": (5534, ROOT, "6eece4905abf5f83e42a89407fe2a483da052bdd0392889049ee733ba6ee5436"),
    "fair": (5535, ROOT + "/trial/chip", "3e123647df2360ea6ecaa22d2dc66609aef8366c69c7c5c3e50cf11dc4441877"),
}


def normalized(raw, root):
    cfg = json.loads(raw)
    pdk = cfg["PDK_ROOT"]
    require(pdk.endswith("/"+KIT) and cfg["meta"]["librelane_version"] == "3.1.0rc1",
            "Expected the historical kit and flow")
    require(len(cfg) == 433 and cfg["CLOCK_PERIOD"] == 20.833333, "Different settings")
    return json.loads(raw.replace(pdk, "KIT").replace(root, "DESIGN"))


def compare(report, files):
    require(set(files) == DESIGNS.keys(), "Missing or extra design")
    observed = {}
    setups = []
    for name, (seq, root, stamp) in DESIGNS.items():
        source = files[name]
        item = report[name]
        require(item["src"] == (b.control.SOURCE if seq == 5534 else b.FAIR["src"]) and
                (item["requested"], item["initial"]) == (40, 46), "Source or density")
        require(source.keys() == set(b.EARLY) | {"resolved.json"}, "Wrong steps")
        resolved = source["resolved.json"]
        setups.append(normalized(resolved, root))
        require(b.digest(resolved.encode()) == stamp, "Changed resolved settings")
        require({k: b.digest(source[k].encode()) for k in b.EARLY} == item["hashes"],
                "Different reports")
        observed[name] = b.extract(source, seq)
        require(item["measurements"] == observed[name], "Wrong measurements")
    require(setups[0] == setups[1], "Settings differ between runs")
    delta = {k: v - observed["candidate_A"][k] for k, v in observed["fair"].items()}
    require(delta == report["fair_minus_candidate_A"] and len(delta) == 24, "Wrong difference")
    return delta


def save(fair, folder, out):
    """Call the source- and archive-checking reader first. Store unmodified input text."""
    report = b.compare(fair, folder)
    require(report == json.loads(PAIR.read_bytes()), "Pair changed")
    names = (*b.EARLY, "resolved.json")
    files = {"candidate_A": {k: (folder / k).read_bytes().decode() for k in names}}
    with ZipFile(fair) as z:
        files["fair"] = {k: z.read("evidence/" + k).decode() for k in names}
    compare(report, files)
    with out.open("xb") as dest:
        dest.write(compress(json.dumps(files, sort_keys=True).encode(), mtime=0))


def check(path):
    require(b.digest(PAIR.read_bytes()) == STAMP, "Changed comparison")
    record = json.loads(PAIR.read_bytes())
    files = json.loads(decompress(path.read_bytes()))
    results = compare(record, files)
    print(f"Both rc1 routes at 46%, 433 identical settings, {len(results)} checked differences.")
    for field in ("sequential", "trial_area_um2", "setup_ns", "hold_ns"):
        print(field, format(results[field], "+.6f"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--pack", nargs=2, type=Path, metavar=("FAIR_ZIP", "CONTROL_DIR"))
    parser.add_argument("file", type=Path, nargs="?", default=RAW)
    args = parser.parse_args()
    if args.pack:
        save(*args.pack, args.file)
    check(args.file)
