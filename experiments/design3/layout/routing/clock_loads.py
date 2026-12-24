# SPDX-License-Identifier: Apache-2.0
"""Recount loads in a placed database, then independently ask STA about fanout."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import dev4
import strength_setup as sta
from dev4 import digest, load, require


SCRIPT = "8771f24d50f3b0e3eff3ef0aac59de4240fc2a0108a73e595d9387ddc8eadf16"


def check_logs(db, timing):
    """One boundary clock, then one internal driver per clock. Include diodes."""
    sizes,drivers,loads,diodes,fail = {},{},Counter(),0,[]
    for line in db.splitlines():
        if line.startswith("Control "):
            fail.append(line)
            continue
        fields=line.split()
        require(len(fields) in (6,7) and fields[0]=="Clock","Malformed OpenDB count")
        name=fields[1]
        count,antennas,boundary,outputs=map(int,fields[2:6])
        require(0<=antennas<=count and name not in sizes,"Invalid clock load")
        if name=="clk":
            require((boundary,outputs,len(fields))==(1,0,6),"Unexpected clock input")
        else:
            require((boundary,outputs,len(fields))==(0,1,7),"Not a singly driven clock")
            require(fields[6] not in drivers,"Repeated clock driver")
            drivers[fields[6]]=name
        sizes[name]=count
        loads[count]+=1
        diodes+=antennas
    require("clk" in sizes and len(sizes)>1,"No clock network")
    expected={pin:sizes[net] for pin,net in drivers.items() if sizes[net]>8}
    observed={}
    for line in timing.splitlines():
        if "(VIOLATED)" not in line:
            continue
        fields=line.split()
        require(len(fields) in (4,5) and fields[-1]=="(VIOLATED)" and
                fields[1]=="8" and fields[0] not in observed,"Invalid limit or pin")
        actual=int(fields[2])
        require(actual>8 and (len(fields)==4 or int(fields[3])==8-actual),"Bad fanout slack")
        observed[fields[0]]=actual
    require("Error:" not in timing and "Setting clock uncertainty to: 0.25" in timing,
            "Missing STA control")
    require(expected==observed,"DB and STA fanout violations differ")
    if expected:
        first=drivers[next(iter(expected))]
        require(fail==["Control 1 expected a routed internal signal on "+first],
                "Missing clock rejection")
    else:
        require(not fail,"Unexpected split attempt")
    return dict(clocks=len(sizes),diodes=diodes,violations=len(expected),
                maximum=max(loads),at_limit=loads[8],
                leaf_at_limit=sum(n.startswith("clknet_leaf_") and k==8 for n,k in sizes.items()),
                histogram={str(n):loads[n] for n in sorted(loads)})


def commands(config,nl):
    """Use the same slow corner as the sizing search. Fanout needs no wire loads."""
    require(config["meta"]["librelane_version"]==dev4.VERSION and
            config["PDK"]==dev4.PDK and config["PL_TARGET_DENSITY_PCT"]==49 and
            config["CTS_APPLY_NDR"]=="none","Wrong experiment")
    require(all(config[k]==v for k,v in sta.SETTINGS.items()) and all(config[k] is None for k in
            (*sta.ABSENT,"PNR_SDC_FILE","SIGNOFF_SDC_FILE","EXTRA_LIBS")),"Different constraints")
    top=config["DESIGN_NAME"]
    require(nl.name==top+".nl.v" and re.fullmatch(r"\w+",top),"Wrong design")
    sdc=Path(config["FALLBACK_SDC"])
    require(digest(sdc)==sta.SDC,"Different base.sdc")
    libs=Path(config["PDK_ROOT"])/dev4.PDK/"libs.ref"
    lines=[sta.UNITS,"define_corners "+sta.SLOW]
    for lib,sha in sta.LIBS:
        path=libs/lib
        require(digest(path)==sha,"Different cell library")
        lines.append(f"read_liberty -corner {sta.SLOW} {sta.quote(path)}")
    lines.extend([f"read_verilog {sta.quote(nl)}",f"link_design {sta.quote(top)}"])
    lines.extend(f"unset -nocomplain ::env({key})" for key in sta.ABSENT)
    lines.extend(f"set ::env({key}) {sta.quote(config[key])}" for key in sta.SETTINGS)
    lines.extend(["set ::env(OPENLANE_SDC_IDEAL_CLOCKS) 0",f"read_sdc {sta.quote(sdc)}",
                  "report_check_types -max_fanout -violators -digits 6 -no_line_splits","exit"])
    return "\n".join(lines)+"\n"


def run(chip,step):
    state=load(step/"state_out.json")
    config=load(step.parent/"resolved.json")
    inputs={k:Path(state[k]) for k in ("odb","def","nl")}
    source=chip/"src/mimic_repair.tcl"
    require(digest(source)==SCRIPT,"Unexpected repair script")
    prefix=source.read_text().split("if {[llength [info commands read_db]]} {")[0]
    require("read_current_odb" not in prefix and "proc split_signal " in prefix,
            "Expected only procedure definitions")
    db=prefix+"\nread_db "+sta.quote(inputs["odb"])+"\n"+(HERE/"clock_loads.tcl").read_text()
    with TemporaryDirectory() as d:
        output=[]
        for tool,script in (("openroad",db),("sta",commands(config,inputs["nl"]))):
            p=Path(d)/(tool+".tcl")
            p.write_text(script)
            output.append(subprocess.check_output([tool,"-no_splash","-exit",str(p)],text=True))
    return dict(source={k:digest(p) for k,p in inputs.items()}|dict(tcl=SCRIPT),
                db=output[0],fanout=output[1],counts=check_logs(*output))


def save(data,path):
    require(not path.exists(),"Keep the prior probe")
    with path.open("xb") as out:
        out.write(gzip.compress((json.dumps(data,indent=2)+"\n").encode(),mtime=0))


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("chip",type=Path)
    parser.add_argument("step",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    doc=run(args.chip.resolve(),args.step.resolve())
    save(doc,args.output)
    print(doc["counts"])
