# SPDX-License-Identifier: Apache-2.0
"""Bind each timed simulator result and independent reread to one certified route."""
from argparse import ArgumentParser
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import re
import sys
import dev4
from reproduce_sta import CORNERS, load, require, sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timed import binding  # noqa: E402

COUNT={"c2":5724,"d2":5726,"e1":5742}
TAG="773f7fb7de14f41ede6586c1e976e08766734a80"
STIMULUS="a37ea9fe262b9fa8312361808808a18f9f77c35eb08ce3b210ccd195fb2c134a"


def receipt(folder,corner):
    require(corner in ("fast","slow"),"Unknown delay corner")
    name=CORNERS[0 if corner=="slow" else 2]
    ref=load(folder/"verified.json")
    setup=load(folder/"timing.json")
    result=load(folder/"result.json")
    token=ref["variant"]
    require(token in COUNT,"Unexpected circuit")
    version=binding.profile(ref,False)
    if version==dev4.VERSION:
        require(binding.DEV4==dev4.identify() and result.get("models")==binding.MODELS,
                "Different dev4 simulation models or toolchain")
        binding.check_reference(ref,setup,None)
    require(ref["clock_ns"]==20.833333 and ref["source"]==setup["source"]
            and ref["initial"]==setup["initial"] and setup["views"]==ref["verified_sha256"],
            "Wrong physical input")
    require(result["variant"]==setup["variant"]==token and result["corner"]==corner and
            result["nl_sha256"]==setup["views"]["nl"] and result["reference"]==TAG and
            result["commands_sha256"]==STIMULUS,"Different simulation")
    require(set(setup["corners"])==set(CORNERS),"Missing static timing corner")
    require(re.fullmatch("[a-f0-9]{64}",setup["spef"]),"Missing extraction")
    for label,info in setup["corners"].items():
        require(all(info[key]==ref["corners"][label][key] for key in ("setup_ns","hold_ns")),
                "Different slack")
        require(all(re.fullmatch("[a-f0-9]{64}",info[k]) for k in ("sdf","original")),
                "Missing delay file")
        require(info["same_file"] is (info["sdf"]==info["original"]),"Wrong delay file comparison")
        if not info["same_file"]:
            require((folder/"repeat.log").is_file() and (folder/"repeat.log").stat().st_size,
                    "Different delay file without timing rerun")
    require(result["sdf_sha256"]==setup["corners"][name]["sdf"],"Wrong annotation")
    saved=folder/"corner.sdf.gz"
    repeated=any(not info["same_file"] for info in setup["corners"].values())
    if repeated or (folder/"repeat.log").exists() or saved.exists():
        require(saved.is_file(),"Missing regenerated annotation")
        with gzip.open(saved,"rb") as data:
            require(file_digest(data,"sha256").hexdigest()==result["sdf_sha256"],
                    "Different regenerated annotation")
    for log in ("sim.log","audit.log"):
        final=(folder/log).read_text().splitlines()[-1]
        require(final==json.dumps(result,sort_keys=True,allow_nan=False),"Audit mismatch")
    require((folder/"vvp.exit").read_bytes()==b"0\n" and
            sha(folder/"run.log")==result["log_sha256"] and
            sha(folder/"paths.txt")==result["paths_sha256"],"Missing raw evidence")
    for k,v in dict(state=COUNT[token],latches=2963,clock_gates=40,replies=104,
                    commands=243,samples=8920,rises=99822,control_ps=[2079802065,2079802265]).items():
        require(result[k]==v,"Unexpected "+k)
    reset=result["reset"]
    require(reset["armed_pins"]=="00000000 00000000 00000000" and
            all(0<=reset[k]<110417 for k in ("state_ps","pins_ps","reset_ps")),"Late reset")
    audit=result["timing"]
    macro=result["macro"]
    require(audit.get("corner")==corner and audit["ignored_conditions"]>0 and
            audit["ignored_check_blocks"]==result["state"]+result["clock_gates"] and
            audit["paths_checked"]>COUNT[token] and audit["extra_paths"]==1 and
            audit["wire_delays"]>audit["zero_wire_delays"]>=0 and
            macro["warnings"]==audit["ignored_conditions"]+audit["ignored_check_blocks"] and
            macro["test_clock_tied_low"] and macro["test_enable_tied_low"] and
            macro["memory_output_bits"]==16,"Timing audit mismatch")
    return dict(result,extraction=setup["spef"],exact_file=setup["corners"][name]["same_file"])


def pair(slow,fast):
    timed={"slow":receipt(slow,"slow"),"fast":receipt(fast,"fast")}
    references=[load(folder/"verified.json") for folder in (slow,fast)]
    if any("toolchain" in ref for ref in references):
        require(references[0]==references[1],"Mismatched dev4 routes")
    for key in ("nl_sha256","variant","extraction","commands_sha256","models","state"):
        require(timed["slow"][key]==timed["fast"][key],"Mismatched corners")
    require(timed["slow"]["sdf_sha256"]!=timed["fast"]["sdf_sha256"],"Repeated delay annotation")
    return timed


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("corner",choices=("fast","slow"))
    args=p.parse_args()
    print(json.dumps(receipt(args.folder,args.corner),indent=2))
