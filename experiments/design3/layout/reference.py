# SPDX-License-Identifier: Apache-2.0
"""Verify the unchanged main reference from the companion submission archive."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from restore import digest, load, require
from measure import KEYS, TYP

ROOT = Path(__file__).resolve().parents[3]
REV = "8ec8012f63ab8b52383e7e13afc81caf73735037"
MAIN = "e25d5a3b407777420b64b6606996e36e449bc5b6"
PIN = "a482f2a593782285135871e64a7ec1c322c2f3e60fffce2c01c15156434ba4a1"


def compare(archive):
    require(digest(archive) == PIN, "Wrong archive")
    src = subprocess.check_output(["git", "rev-parse", REV+":src", MAIN+":src"], cwd=ROOT, text=True).splitlines()
    require(len(src) == 2 and src[0] == src[1], "Changed RTL")
    row = load(ROOT/"experiments/design2/results/base-40.json")
    with ZipFile(archive) as z:
        def read(s):
            return z.read("tt_submission/"+s)

        job = json.loads(read("commit_id.json"))
        require(job["commit"] == REV and job["workflow_url"].endswith("/51025505065"), "Wrong build")
        settings = json.loads(read("resolved.json"))
        require(settings["CLOCK_PERIOD"] == 20.833333 and settings["PL_TARGET_DENSITY_PCT"] == 40 and
                settings["OPENROAD_THREADS"] == 5 and settings["DRT_OPT_ITERS"] == 60, "Reference settings")
        names = {"nl": "v", "gds": "gds", "lef": "lef", "spef": "nom.spef"}
        views = {k: sha256(read("tt_um_tor1121_mimic."+suffix)).hexdigest() for k, suffix in names.items()}
        require(views["nl"] == row["nl_sha256"], "Different routed netlist")
        items = list(csv.reader(read("stats/metrics.csv").decode().splitlines()))
        require(len(items) == len(dict(items)), "Duplicate metric")
        data = dict(items)
    keys = dict(KEYS)
    for k in ("design__lvs_error__count", "magic__drc_error__count", "magic__illegal_overlap__count"):
        keys[k] = k
    values = {k: float(data[name]) for k, name in keys.items()}
    for rail in ("VPWR", "VGND"):
        key = f"design_powergrid__drop__worst__net:{rail}__corner:{TYP}"
        values[rail+"_mV"] = round(float(data[key])*1000, 6)
    require(all(x == row[k] for k, x in values.items()), "Different reference measurement")
    return dict(source=src[0], reference=MAIN, run=51025505065, artifact=17546564322, archive_sha256=PIN,
                requested=40, clock_ns=settings["CLOCK_PERIOD"], views=views, metrics=values)


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2))
