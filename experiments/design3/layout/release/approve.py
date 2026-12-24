# SPDX-License-Identifier: Apache-2.0
"""Refuse a launch without both measured path graphs on the pinned database."""
import gzip
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent),str(HERE.parent.parent/"checks")]
import archives
from rc1.all_guides import check, digest, DATABASE, ORIGINAL
from release.prepare import OVERLAY
from rc1.pin_paths import certify


def load(p):
    return json.loads(p.read_bytes())


def inspect(root,reference,record):
    check(load(root/"manifest.json")["overlay"]==OVERLAY and
          load(root/"manifest.json")["original"]==ORIGINAL,"Unexpected guide code")
    expected = set(reference["screen"]["before_split"]) | set(reference["blocked"])
    paths = []
    for key,flag,version in (("rc1","rc1","3.1.0rc1"),("release","final","3.1.0")):
        folder = root/key
        check((folder/"version.txt").read_text().strip()=="lln-26.4.post5" and
              (folder/"selection.txt").read_text().strip()==version+" e73adb4045731ddec21634146d536380057f6a26",
              "Wrong router or PDK")
        log = (folder/"log").read_text()
        check("CONNECTED "+flag in log.splitlines() and "DRT-0179" in log and
              not re.search(r"\[ERROR |DRT-0218|Traceback",log) and
              re.findall(r"DRT-0157.*?Number of guides:\s*(\d+)",log)==["514836"],
              "Unfinished native input")
        result = load(folder/"projected.json")
        table = json.loads(gzip.decompress((folder/"paths.json.gz").read_bytes()))
        check(digest(table)==result["inventory"]==record["inventory"] and
              result["counts"]==record["counts"] and len(table)==43883,
              "Different projected paths")
        check(result["issues"]==527,"Unexpected initial span-only inventory")
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            certify(folder,dest)
            pins = load(dest/"pins.json")
            check(pins==load(folder/"pins.json")==record["physical"] and
                  pins["unresolved"]==0 and pins["through_pin"]+pins["direct"]==43883,
                  "Failed physical pin graph")
            check(gzip.decompress((folder/"witness.json.gz").read_bytes())==
                  gzip.decompress((dest/"witness.json.gz").read_bytes()),
                  "Changed pin evidence")
        check(result["watched"]=={k:table[k] for k in expected},"Lost an original exception")
        check(all(v[0]>0 and v[1]>0 and v[2]>=1 and v[4:6]==[0,0] for v in table.values()) and
              sum(v[3] for v in table.values())==145363,"Connectivity or access failure")
        paths.append(table)
    check(paths[0]==paths[1],"Different release guide paths")
    probe = load(root/"release/probe.json")
    check(probe==load(root/"rc1/guide-audit.json") and probe["input_odb"]==DATABASE,
          "Different guide audit")
    for name,count in (("probe",2),("final",0)):
        item = load(root/("release/"+name+".json"))
        check(item["status"]=="applied" and item["overlay"]==OVERLAY and
              item["counts"]==reference["protected"]["counts"] and item["original"]==ORIGINAL and
              ("Moved "+str(count)+" short links") in (root/("release/"+name+".log")).read_text(),
              "Different protected edit set")
    print("Verified both native graphs and 145363 terminal contacts",record["inventory"])


if __name__=="__main__":
    proof = load(HERE/"paths.json")
    prior = load(HERE.parent/"rc1/connectivity.json")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"data"
        archives.restore([proof["archive"]],root,[],Path.cwd(),"--fetch" in sys.argv)
        inspect(root/proof["archive"]["folder"],prior,proof)
