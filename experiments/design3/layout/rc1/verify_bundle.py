# SPDX-License-Identifier: Apache-2.0
"""Bind the entire saved snapshot and both timing readings to one pilot."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rc1.inputs import BASIS, KIT, SOURCE, VERSION, check, require
from rc1.record import read
from restore import digest, load


def verify(build, evidence):
    final = build/"final"
    record = load(evidence/"verified.json")
    require((record["stage"], record["basis"], record["version"]) == (SOURCE, BASIS, VERSION)
            and (evidence/"selection.txt").read_text().strip() == VERSION+" "+KIT,
            "Different rc1 layout inputs")
    require(digest(build/"resolved.json")==digest(evidence/"resolved.json"), "Changed layout config")
    check(load(build/"resolved.json"), resolved=True)
    hashes = {str(p.relative_to(final)):digest(p) for p in final.rglob("*") if p.is_file()}
    require(hashes==load(evidence/"final-hashes.json"), "Changed layout files")
    require(digest(evidence/"rc1.json")==record["rc1_sha256"] and
            load(evidence/"rc1.json")==read(evidence), "Route or timing mismatch")
    for kind in ("def","nl","pnl","sdc","spef","lef","gds","odb"):
        found, = [v for k,v in hashes.items() if k.startswith(kind+"/")]
        require(found==record["verified_sha256"][kind], "Different view "+kind)
    return record["verified_sha256"]


if __name__ == "__main__":
    print("VIEWS", json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True))
