# SPDX-License-Identifier: Apache-2.0
"""Bind the entire saved snapshot and both timing readings to one pilot."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rc1.inputs import BASIS, KIT, SOURCE, VERSION, RELEASE, check, require
from rc1.record import read, label
from restore import digest, load


def snapshot(build,evidence,version):
    """Prove identity even for a completed layout with failing signoff."""
    final = build/"final"
    require((evidence/"selection.txt").read_text().strip()==version+" "+KIT and
            (evidence/"stage.txt").read_text().split()[-1]==SOURCE and
            (evidence/"flow-revision").read_text().strip()==BASIS,"Different layout inputs")
    require(digest(build/"resolved.json")==digest(evidence/"resolved.json"), "Changed layout config")
    check(load(build/"resolved.json"), resolved=True,version=version)
    hashes = {str(p.relative_to(final)):digest(p) for p in final.rglob("*") if p.is_file()}
    require(hashes==load(evidence/"final-hashes.json"), "Changed layout files")
    fields = {}
    for kind in ("def","nl","pnl","sdc","spef","lef","gds","odb"):
        fields[kind], = [v for k,v in hashes.items() if k.startswith(kind+"/")]
    require("metrics.json" in hashes,"Missing final metrics")
    return fields


def verify(build,evidence,version=VERSION):
    fields = snapshot(build,evidence,version)
    record = load(evidence/"verified.json")
    require((record["stage"],record["basis"],record["version"])==(SOURCE,BASIS,version),
            "Different certified inputs")
    path = evidence/(label(version)+".json")
    require(digest(path)==record[label(version)+"_sha256"] and
            load(path)==read(evidence,version), "Route or timing mismatch")
    require(fields==record["verified_sha256"],"Different saved views")
    return fields


if __name__ == "__main__":
    mode = sys.argv[3:]
    require(mode in ([],["--release"],["--diagnostic-release"]),"Unknown view check")
    if mode==["--diagnostic-release"]:
        print("DIAGNOSTIC VIEWS",json.dumps(snapshot(Path(sys.argv[1]),Path(sys.argv[2]),RELEASE),
                                            sort_keys=True))
    else:
        print("VIEWS",json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),RELEASE if mode else VERSION),
                                 sort_keys=True))
