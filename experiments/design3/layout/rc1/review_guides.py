# SPDX-License-Identifier: Apache-2.0
"""Check the read-only rc1 experiment against its archived evidence, including every net."""
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/"guides"),str(HERE.parent.parent/"checks")]
import archives
import all_guides as ag
from diagnose import obstruction
import verify

require = ag.check


def load(path):
    return verify.load(path)


def packed(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def message(log,label):
    line, = [x for x in log.splitlines() if x.startswith(label+" {")]
    return json.loads(line[len(label)+1:])


def compare_control(record,root):
    screen = root/"rc1-full-guide-scan"
    first = root/"rc1-native-guide-reader"
    before = message((screen/"scan.log").read_text(),"BEFORE")
    require(before["components"]==record["input_components"] and before["nets"]==43886,
            "Different initial graph")
    original = (first/"control.log").read_text()
    require(message(original,"NATIVE INPUT")==record["input"],"Different negative control")
    errors = [s for s in original.splitlines() if s.startswith("[ERROR ")]
    warnings = [s for s in original.splitlines() if s.startswith("[WARNING DRT-")]
    require(errors==record["control"]["observed"]==[record["control"]["expected"]] and
            warnings==record["control"]["warnings"],"Changed router result")
    require("NATIVE GUIDE START control" in original and "DRT-0157" in original and
            "514833" in original and "NATIVE GUIDE PASS" not in original,"Missing raw guides")
    stop = (first/"planned.log").read_text()
    require('File "/obstacle.py", line 141' in stop and record["standalone"]["error"] in stop and
            "Moved " not in stop and "NATIVE GUIDE START" not in stop, "Wrong stop")


def compare_scan(record,folder):
    scan = folder/"scan"
    reader = folder/"reader"
    audit = load(scan/"guide-audit.json")
    verify.validate(audit)
    require(audit==load(reader/"guide-audit.json") and
            audit["input_odb"]==record["input"]["database"]==ag.DATABASE and
            audit["original"]==record["planner_sha256"]==ag.ORIGINAL and
            audit["overlay"]==load(folder/"manifest.json")["overlay"],"Different guide runs")
    stopped = obstruction(audit)
    require(stopped==load(scan/"blocked.json")==load(reader/"blocked.json")==record["blocked"],
            "Original guard predicate changed")
    report = load(scan/"guide-result.json")
    nets = packed(scan/"all-nets.json.gz")
    issues = packed(scan/"issues.json.gz")
    require(ag.digest(nets)==report["inventory"] and len(nets)==43886 and
            sum(v[2] for v in nets.values())==514833,"Different saved net population")
    require(sum(v[3] for v in nets.values())==report["counts"]["guides"] and
            Counter(str(v[4]) for v in nets.values())==record["input_components"],
            "Guide total or initial components changed")
    require(sorted(n for n,v in nets.items() if v[7]!=v[8])==report["changed"] and
            len(report["changed"])==report["changed_count"] and
            not set(report["changed"]).intersection(stopped),"Changed protected net or edit set")
    require(nets[ag.TARGET]==report["target"] and report["target"][2:7]==[95,97,2,1,0],
            "Changed failed receiver")
    require(sorted(n for n,v in nets.items() if v[4]>1)==report["before_split"],
            "Changed input split set")
    require(set(report["exceptions"])==set(issues)=={n for n,v in nets.items()
            if v[5]>1 or v[6] or (not v[3] and v[1]>=2 and v[0] not in ("POWER","GROUND"))},
            "A discrepancy was dropped")
    for n,r in issues.items():
        require(r["components"]==nets[n][5] and len(r["missing"])==nets[n][6] and
                ag.digest(r["rows"])==nets[n][8],"Different guide geometry or pin coverage")
    require(record["screen"]==report,"Different screen")
    return report


def compare_native(record,folder,report):
    reader = folder/"reader"
    proof = load(reader/"native.json")
    log = (reader/"log").read_text()
    require(proof==record["reader"]==message(log,"NATIVE INPUT")==message(log,"NATIVE GUIDE PASS"),
            "Different native read")
    require(all(k in log for k in ("DRT-0178","DRT-0179","DRT-0245")) and
            not re.search(r"\[ERROR |DRT-0218|Traceback",log) and
            re.findall(r"DRT-0157.*?Number of guides:\s*(\d+)",log)==["514836"],"Incomplete read")
    require(all(proof["counts"][k]==report["counts"][k] for k in
                ("guides","nets","guided","guided_pins")),"Different reader input")
    require(report["failed"]==len(report["exceptions"])==57 and
            not report["changed_exceptions"] and report["counts"]["missing_contacts"]==0,
            "Unexpected screen result")
    require(set(report["before_split"])==set(report["exceptions"])|set(report["changed"]) and
            set(report["changed"])=={"_16068_","net16912"},"Different short links")
    require(ag.file_hash(reader/"guide-audit.json")==record["protected"]["audit"] and
            ag.file_hash(reader/"blocked.json")==record["protected"]["refused"],"Changed audit")


def main():
    record = load(HERE/"connectivity.json")
    require(record["original_run"]==51494483092 and not record["layout_started"] and
            record["final_views"] is None and record["standalone"]["after"] is None,"Wrong scope")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"receipts"
        archives.restore(record["archive"],root,[],Path.cwd(),"--fetch" in sys.argv)
        for a in record["archive"]:
            require((root/a["folder"]/"version.txt").read_text().strip()==record["openroad"],
                    "Different tool version")
        compare_control(record,root)
        trial = root/"rc1-protected-guide-inventory"
        report = compare_scan(record,trial)
        compare_native(record,trial,report)
        print("Reproduced the stopped preflight",report["counts"])


if __name__=="__main__":
    main()
