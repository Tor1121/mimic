# SPDX-License-Identifier: Apache-2.0
"""Read the raw pre-layout checks for one staged design. Partial runs never qualify."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import pins
from receipt import collect

HERE=Path(__file__).resolve().parent
VARIANTS=json.loads((HERE.parent/"identity.json").read_bytes())["variants"]
PIN_JOBS={"latch":"order lockstep edges two outputs","ff":"order lockstep edges two outputs",
          "links":"overlap reports retry recover timer return image",
          "package":"pages chip additional features","repair":"recover image"}
BOARD={"24":("test_wrapper","selftest_through_the_header la_demo_through_the_header "
            "talk_demo_through_the_header usb_demo_meets_a_computer eth_demo_sends_udp "
            "eth_ping_answers_a_computer"),
       "48":("test_session","internal_checks shared_wire_and_stretch full_speed_keyboard")}
REPLAYS=("common","device","heldout")
# pytest appends a rounded wall clock when a run lasts at least a minute.
PYTEST_TIME=r"[0-9]+(?:\.[0-9]+)?s(?: \([0-9]+:[0-5][0-9]:[0-5][0-9]\))?$"
PLAN=(*REPLAYS,"formal","examples","latch","ff","package","links","interface")
BASE=("fifo_gates fifo_cover fifo_scratch fifo_prove seq_cover seq_prove wdt_prove wdt_cover "
      "reset_cover reset_prove store_prove store_cover spi_fastwrite spi_fastcover_off "
      "spi_prove spi_fastwrite_off spi_prove_off spi_cover spi_fastcover cfg_prove cfg_cover "
      "crc_prove crc_cover mrx_prove mrx_cover sm_cover sm_prove mrx48_prove mrx48_cover "
      "mrx_track_prove mrx_track_cover").split()
PROGRAM_PASS="i2c i2c_cover ow ow_cover spi spi_cover usb usb_cover can can_slot can_cover".split()
PROGRAM_FAULT=("i2c_nop i2c_late ow_nop ow_late spi_nop spi_fast spi_short usb_nop usb_late "
               "can_early can_late").split()


def require(cond,message):
    if not cond:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def identity(path,variant):
    doc=VARIANTS[variant]
    for key in ("tree","src"):
        require((path/key).read_text().splitlines()==[doc[key]],"Different "+key)


def plans(supplement,chip):
    log=(supplement/"pin.log").read_text()
    for i in range(4):
        name=f"plan-{i}"
        folder=supplement/name
        for file in ("mimic_sm.v","mimic_regs.vh","pin_plan.v"):
            ref=chip/("verif/formal" if file=="pin_plan.v" else "src")/file
            require(digest(folder/"src"/file)==digest(ref),"Pin plan changed")
        require(log.count("/"+name+"] DONE (PASS, rc=0)")==1 and
                (folder/"status").read_text().split()[0]=="PASS","Pin plan failed")
    require(log.count("] DONE (")==4,"Unexpected pin plan")
    return digest(supplement/"pin.log")


def proofs(log,extra=None):
    require(re.search(r"^Ran 43 tests in [\d.]+s\s+OK$",log,re.M),"Layout tests")
    # The tool pads a single-digit UTC hour with one space.
    stamp=r"(?: [0-9]|[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    done=re.findall(r"^SBY "+stamp+r" \[([^\]]+)\] DONE \((\w+), rc=(\d+)\)$",log,re.M)
    expected=Counter((n,"PASS","0") for n in BASE+["check"]*19)
    expected.update([("mrx_boundary","FAIL","0"),("sm_boundary","FAIL","0"),("check","FAIL","2")])
    if not extra:
        expected.update((f"pin_plan_sm{i}","PASS","0") for i in range(4))
    require(Counter(done)==expected and log.count("] DONE (")==len(done),"Unexpected proof outcomes")
    rows=re.findall(r"^  (\w+) (\w+) in [\d.]+ s$",log,re.M)
    require(Counter(rows)==Counter([(k,"PASS") for k in PROGRAM_PASS]+
                                   [(k,"FAIL") for k in PROGRAM_FAULT]),"Program proofs")
    entry=dict(layout=43,proof_or_cover=54,controls=3,programs=11,program_controls=11)
    if extra:
        entry["additional_pin_log"]=extra
    return entry


def examples(log):
    counts=re.findall(r"^cases: (\d+) +instructions compared: (\d+) +mismatching cases: (\d+)$",log,re.M)
    require(counts==[("10000","1194029","0"),("3400","609513","0"),("3000","500226","0")],
            "Different emulator scope or mismatch")
    require(re.findall(r"^programs: (\d+) from (\d+) files under ",log,re.M)==
            [("34","24"),("22","11")],"Examples")
    require(len(re.findall(r"^70 passed in "+PYTEST_TIME,log,re.M))==1,"Assembler checks")
    known=Counter()
    for n,category in re.findall(r"^ +(\d+)  (\S+)$",log,re.M):
        if category.startswith("known:") or category in ("limit","starved","deadlock"):
            known[category]+=int(n)
    corrections=re.findall(r"^corrections applied to rp2040js: out32 (\d+), exec16 (\d+)$",log,re.M)
    require(len(corrections)==3 and sum(known.values())==16400,"Missing stopping reasons")
    return dict(cases=16400,instructions=sum(int(b) for _,b,_ in counts),mismatches=0,
                assembler=70,stops=dict(known),emulator_corrections=corrections)


def repeat(path):
    entries=path/"repeat.tsv"
    require(entries.read_bytes()==(HERE/"evidence/conditional-decoders.tsv").read_bytes(),
            "Different decoder set")
    log=(path/"repeat.log").read_text()
    require(log.count("replayed on the Verilog: 4 tests, 4 chips, 108557 clocks")==1 and
            re.fullmatch(r"4 passed, 60 deselected in "+PYTEST_TIME,log.splitlines()[-1]),
            "Decoder outcomes")
    for decoder in ("seven_segment","caliper"):
        require(decoder in (path/(decoder+".txt")).read_text(),"Decoder unavailable")
    return dict(tests=4,clocks=108557,tsv_sha256=digest(entries))


def software(folder,key,variant,chip,supplement):
    identity(folder,variant)
    raw=folder/"run.log"
    log=raw.read_text()
    require(log.splitlines()[-1]=="completed "+key,"Missing successful end of "+key)
    if key=="formal":
        if variant=="c2":
            identity(supplement,variant)
            return proofs(log,plans(supplement,chip))
        return proofs(log)
    if key=="examples":
        return examples(log)
    directory=folder/key
    result=collect(key,directory)
    require(result["tree"]==VARIANTS[variant]["tree"],"Replay tree")
    require(json.loads((directory/"receipt.json").read_bytes())==result,"Changed replay summary")
    require(not re.search(r"(^SKIPPED |[0-9]+ (skipped|xpassed|failed|errors?)[ ,])",
                          (directory/"pytest.log").read_text(),re.M),"Replay skipped or failed")
    if key=="device":
        if variant=="c2":
            identity(supplement,variant)
        result["repeated"]=repeat(supplement if variant=="c2" else folder)
    return result


def pin_suite(folder,key,variant,chip):
    src=folder/"receipt.json"
    report=json.loads(src.read_bytes())
    require(report["tree"]==VARIANTS[variant]["tree"],"Pin source")
    require(report["storage"]==("latch" if key=="latch" else "ff"),"Wrong circuit")
    groups=set(PIN_JOBS[key].split())
    if variant=="d2" and key in ("latch","ff"):
        groups.add("issue")
    if variant=="e1" and key in ("latch","ff"):
        groups.add("measured")
    require(set(report["checks"])==groups,"Missing pin tests for "+key)
    counts={}
    for name,check in report["checks"].items():
        raw=pins.receipt(folder/(name+".xml"),pins.discovered(chip,name))
        raw["log_sha256"]=digest(folder/(name+".log"))
        require(raw==check and raw["duration_ns"]>0,"Pin report changed "+name)
        counts[name]=raw["passed"]
    return dict(cases=counts,passed=sum(counts.values()),receipt=digest(src))


def interfaces(folder,variant,chip):
    doc=VARIANTS[variant]
    require((folder/"tree").read_text().strip()==doc["tree"],"Interface tree")
    staged=(folder/"stage.txt").read_text()
    for label,key in (("tree","tree"),("src/","src")):
        require("Design 3 "+label+" "+doc[key]+"\n" in staged,"Staged interface "+key)
    edge=(folder/"edges.log").read_text()
    require(re.findall(r"^PASS (.+)$",edge,re.M)==["page retention 0000e029","startup SCK e0",
            "page retention 0000e029","host","widths"],"Interface controls")
    require(len(re.findall(r"^FATAL:",edge,re.M))==15 and
            len(re.findall(r"^mimic_\w+\.v:\d+:\d+ .+ -> ",edge,re.M))==15,"Interface faults")
    host=(folder/"host.log").read_text()
    require(re.findall(r"^PASS: (\d+) of (\d+) (pings|datagrams) ",host,re.M)==
            [("5","5","pings"),("5","5","pings"),("4","4","pings"),("5","5","datagrams")],
            "Live network coverage")
    require(re.search(r", [1-9]\d* x IPv6",host),"Missing IPv6 interference")
    tests={k:sorted(module+"."+n for n in names.split()) for k,(module,names) in BOARD.items()}
    tests["ram"]=[n for n in pins.discovered(chip,"chip") if n.startswith("test_store_chip.")]
    require(len(tests["ram"])==15,"Store tests")
    reports={}
    for name,suite in tests.items():
        raw=folder/(name+".xml")
        row=pins.receipt(raw,suite)
        require(row["duration_ns"]>0,"Empty board test")
        reports[name]=dict(passed=row["passed"],sha256=digest(raw))
    return dict(pings=14,datagrams=5,edits=15,boards=reports,
                host=digest(folder/"host.log"),edges=digest(folder/"edges.log"),
                extra=pin_suite(folder/"repair","repair",variant,chip))


def run(root,variant,chip,jobs):
    document=VARIANTS[variant]
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=chip,text=True).strip()
    require(git("write-tree")==document["tree"] and git("write-tree","--prefix=src/")==document["src"],
            "Different staged design")
    git("diff","--exit-code","--quiet")
    require(len(jobs)==len(set(jobs)) and set(jobs)<=set(PLAN),"Unknown or repeated check")
    supp=root/(variant+"-supplement")
    results={}
    for key in jobs:
        folder=root/(variant+"-"+key)
        if key=="interface":
            result=interfaces(folder,variant,chip)
        elif key in PIN_JOBS:
            result=pin_suite(folder,key,variant,chip)
        else:
            result=software(folder,key,variant,chip,supp)
            result["log_sha256"]=digest(folder/"run.log")
        results[key]=result
    git("diff","--exit-code","--quiet")
    return dict(variant=variant,src=document["src"],tree=document["tree"],
                complete=set(results)==set(PLAN),checks=results)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("downloads",type=Path)
    p.add_argument("variant",choices=["c2","d2","e1"])
    p.add_argument("chip",type=Path)
    p.add_argument("--only",choices=PLAN,nargs="+")
    args=p.parse_args()
    report=run(args.downloads.resolve(),args.variant,args.chip.resolve(),args.only or PLAN)
    print(json.dumps(report,indent=2,sort_keys=True))
