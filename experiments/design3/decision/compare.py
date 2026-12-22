# SPDX-License-Identifier: Apache-2.0
"""Join nine measured layouts without mixing source trees or rounding first."""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
LAB=HERE.parent
sys.path.insert(0,str(LAB/"layout"))
import assess
from restore import CURRENT, LEGACY, load, require, toolchain

TAG="773f7fb7de14f41ede6586c1e976e08766734a80"
MAIN="6034bc5cc17e9226092f7fc50cb24db48e83c659"
MEASURED=LAB/"pico/measured"
EXPECT={"main":"63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb",
        "candidate-A":"9ee3be291a15e3c1265f8ba729b41dde86263eca"}
INPUTS={
 "main":[
    ("results/guard330-40","c197175d5c94d285838a2448b83e32bab44b7b6bc34413dce49683b13390622f"),
    ("results/guard330-47","dc3774143c34a3a3fd4cbe8440c6abeaff993be8f2fa357f7e18fa942cb1d41c"),
    ("results/split-48","ab01a72143ca263ef0b7d507ea2fe557006abe765f373e5b2a29eb5e44ae9451")],
 "candidate-A":[
    ("combined/joined-40","2de31fcba7e5a74cc471e3a3d124d1623ee1c6ff493639dc271d6584004ece55"),
    ("combined/joined-47","d3c0295dbc25e2b43b0602f94e2a867799a7ad56dea659a24c251ba8bd6b100f"),
    ("combined/joined-48","43737549106bb09ee044553404824dcf78a97e46f7b6bc970e319a077ad8acf9")]}
CORNERS=(assess.SLOW,assess.TYP,assess.FAST)
ERRORS=("drc","antenna","antenna_pins","open","slew","cap","fanout","setup_fail","hold_fail",
        "grid","design__lvs_error__count")
COUNTS=("cells","area_um2","wire_um")


def git(*cmd):
    return subprocess.check_output(["git",*cmd],cwd=HERE)


def baseline(name):
    """All six reports are direct reads from a single frozen commit."""
    rows=[]
    if name=="main":
        require(git("rev-parse",MAIN+":src").decode().strip()==EXPECT["main"],"Main source changed")
    for path,expected in INPUTS[name]:
        entry=TAG+":experiments/design2/reserve/"+path+".json"
        data=git("show",entry)
        require(sha256(data).hexdigest()==expected,"Reference report changed")
        row=json.loads(data)
        require(row["selection"]["src"]==EXPECT[name],"Wrong comparison source")
        require(row["scope"]=="gds" and row["librelane_status"]==0,"Incomplete reference")
        require(row["checks"]["latches"]==(2931 if name=="main" else 2963),"Reference latch count")
        require(row["checks"]["routed_gate"]==(58 if name=="main" else 64),"Reference gate suite")
        row.update(src=EXPECT[name],receipt=entry,receipt_sha256=expected)
        rows.append(row)
    return rows


def preliminary(path):
    facts=load(path)
    name=facts["variant"]
    identity=assess.IDENTITY["variants"][name]
    require(facts["source"]==identity["src"] and facts["staged_tree"]==identity["tree"],
            "Wrong exploratory source")
    require(facts["clock_ns"]==20.833333 and facts["tool_exit"]==0
            and facts["phase"]=="post-route" and not any(facts["reported_checks"].values()),
            "Incomplete route")
    row=facts["metrics"]
    require(not {"toolchain","toolchain_version","historical"}.intersection(row),
            "Unexpected layout metadata in measurements")
    if toolchain(facts)==CURRENT:
        require(facts["reported_checks"].get("power")==0,"Missing dev4 power verification")
        row["toolchain"]=facts["toolchain"]
        row["reported_checks"]=facts["reported_checks"]
        if "power" in facts:
            row["power"]=facts["power"]
    require(row["request"]==facts["requested"],"Wrong density")
    row.update(variant=name,src=facts["source"],corners=dict(facts["corners"],
               unused_clock_outputs=facts["unused_clock_outputs"]),unverified=True)
    return row


def reviewed(paths,preview):
    loaded=[]
    for path in paths:
        raw=path.read_bytes()
        row=preliminary(path) if preview else json.loads(raw)
        require(row["variant"] in ("c2","d2","e1"),"Unexpected design")
        row.update(receipt=path.name,receipt_sha256=sha256(raw).hexdigest())
        loaded.append(row)
    require(len({r["variant"] for r in loaded})==1,"Mixed designs")
    require(len({toolchain(r) for r in loaded})==1,"Mixed layout toolchains")
    if not preview:
        verdict=assess.current_decision(loaded)
        require(verdict["physical_bar"],"No physical pass")
        for row in loaded:
            assess.submission(row)
        loaded=[loaded[i] for i in verdict["selection"]]
        for row in loaded:
            require(not row.get("unverified"),"Not certified")
            c=row["checks"]
            require(c["routed_gate"]==64 and c["latches"]==2963,"Changed basic suite")
            for extra in ("additional","links","return","overlay","inherited","pair","timed"):
                require(c.get(extra),"Missing "+extra)
    return sorted(loaded,key=lambda row:row["initial"])


def route(row):
    summary={k:row[k] for k in ("src","request","initial","least_congested","macro_um2",
                *COUNTS,"VPWR_mV","VGND_mV","disconnected","nl_sha256","def_sha256",
                "magic__drc_error__count","receipt","receipt_sha256")}
    version=toolchain(row)
    summary.update(toolchain_version=version,historical=version==LEGACY)
    if version==CURRENT:
        summary["toolchain"]=row["toolchain"]
    require(all(row[k]==0 for k in ERRORS),"Physical violation")
    entries=assess.reviewed_overlaps(row, preview=row.get("unverified") is True)
    require(row[assess.feedback.METRIC]==entries,"Unreviewed extraction markers")
    summary["overlap_entries"]=entries
    require(row["VPWR_connected"] and row["VGND_connected"] and row["disconnected"]==1,
            "Connectivity")
    require(row["macro_um2"]==79673.7 and row["magic__drc_error__count"]>0,"Missing SRAM")
    info=row["corners"]
    for corner in CORNERS:
        require(all(info[corner][k]==0 for k in ("setup","hold","slew","cap","fanout","unexplained")),
                "Bad corner")
    summary["setup_ns"],summary["hold_ns"]=assess.minimum_slacks(row)
    require(info[assess.SLOW]["setup_ns"]==row["setup_ns"] and
            info[assess.FAST]["hold_ns"]==row["hold_ns"],"Mismatched slow or fast reading")
    summary["corner_ns"]=[[info[c]["setup_ns"],info[c]["hold_ns"]] for c in CORNERS]
    summary["unused_clocks"]=info["unused_clock_outputs"]
    if row.get("unverified"):
        return summary
    c=row["checks"]
    require(c["precheck"]==10 and c["overlap_entries"]==entries and c["supply_stripes"]==22 and
            c["magic_inside"]==summary["magic__drc_error__count"] and c["magic_outside"]==0 and
            c["original_pin_list_sha256"]==assess.PIN_LIST and
            all(c[k] is True for k in ("equivalent_zero","equivalent_one","mutant_rejected")),
            "Incomplete post-layout checks")
    if row["src"]==EXPECT["main"]:
        resume=row["gds_resume"]
        require(resume["stage"]=="Magic.StreamOut" and resume["results_through_ir"]==0,
                "Unexpected restart")
        prior=resume["restored_sha256"]
        require(prior["def/<top>.def"]==row["def_sha256"],"Changed placement on resume")
        netlist=prior["nl/<top>.nl.v"]
    else:
        netlist=row["routed_netlist_at_ir_sha256"]
    require(row["nl_sha256"]==info["nl_sha256"]==netlist,"Netlist mismatch")
    require(summary["setup_ns"]>=0.5 and summary["hold_ns"]>=0.15,"Below minimum")
    summary.update(gds_sha256=row["gds_sha256"],checks=c)
    if "selection" in row:
        if "ordinary" in row:
            orig=row["ordinary"]
            require(toolchain(orig)==version,"Mixed hold repair toolchains")
            change={k:row[k]-orig["timing"][k] for k in COUNTS}
            for k,value in zip(("setup_ns","hold_ns"),assess.minimum_slacks(orig)):
                change[k]=summary[k]-value
        else:
            require(version==LEGACY,"Missing dev4 hold repair input")
            change=row["change"]
        comp=row["compare"]
        extra=sum(comp["added"].values())
        # Antenna repair can place more cells on a held route.
        # The two frozen references record their diode counts separately.
        if "ordinary" not in row:
            require(change["cells"]==extra+row["diodes_after"]-row["diodes_before"],
                    "Net cell change does not match delay cells plus diode change")
        require(extra>0 and
                comp["positions_checked"]==comp["original_cells_checked"]>0 and
                comp["pins_checked"]==row["selection"]["selected"],"Bad delay comparison")
        summary.update(cost=change,delay_cells=extra,taps=comp["pins_checked"],fixed_positions=comp["positions_checked"])
    return summary


def group(name,records):
    require(len(records)==3,"Need three placements")
    require(len({r["src"] for r in records})==1,"Different sources")
    versions={toolchain(r) for r in records}
    require(len(versions)==1,"Mixed layout toolchains")
    version,=versions
    for key in ("def_sha256","initial","nl_sha256"):
        require(len({r[key] for r in records})==3,"Repeated placement")
    rows=[route(r) for r in records]
    known=["checks" in r for r in rows]
    require(all(known) or not any(known),"Partially checked group")
    peak=max(rows,key=lambda r:(r["hold_ns"],r["setup_ns"]))
    return dict(name=name,checked=all(known),rows=rows,toolchain_version=version,
                historical=version==LEGACY,eligible=all(known) and version==CURRENT,
                smallest_setup_ns=min(r["setup_ns"] for r in rows),
                smallest_hold_ns=min(r["hold_ns"] for r in rows),
                recommended_initial=peak["initial"] if all(known) else None)


def followup(row,number,printed):
    """Bind each D3Y entry to the independent board word and check the out-of-range rule."""
    key=row["row"]
    require(row["evidence"]=="printout" and
            row["source"]==f"pico-2026-12-22-d3y.txt:{number+1}" and
            printed.split()==["D3Y",f"{number:03d}",key,row["pico"]],"Changed D3Y measurement")
    if key.startswith("side-"):
        _,count,optional,latch,field=key.split("-")
        offset=int(count)-5
        mask=(1<<(5-int(optional)))-1
        prior,bits=int(latch,16),int(field,16)
        def write(position):
            if optional=="1" and not bits&16:
                return prior
            return (prior&~(mask<<position))|((bits&mask)<<position)
        require(write(0)==int(row["prior"],16)==int(row["E1"],16) and
                write(offset)==int(row["alternative"],16)==int(row["pico"],16),
                "D3Y clip or shift rule")
        effect="W"
    else:
        require(row["prior"]==row["C2"] and row["alternative"]==row["pico"]==row["E1"],
                "D3Y ordinary prediction")
        effect="R" if key.startswith("pindirs-") else "H" if key.endswith("-first") else "Y"
    require(row["host_idle"]==("-" if row["different"]=="-" else effect),"D3Y host classification")


def measurements(path=MEASURED/"rows.tsv"):
    """Recount the printed and transcribed observations, preserving D3T calibration."""
    raw=path.read_bytes()
    names=("main","candidate-A","C2","E1","D2")
    reader=csv.DictReader(raw.decode().splitlines(),delimiter="\t",quoting=csv.QUOTE_NONE)
    require(reader.fieldnames==["source","probe","row","prior","alternative","pico",
                                *names,"different","host_idle","evidence"],"Pico column names")
    rows=list(reader)
    require(all(None not in r and None not in r.values() and
                r["main"]==r["candidate-A"] for r in rows),"Pico row shape or reference mismatch")
    latest=[r for r in rows if r["probe"]=="D3Y"]
    if latest:
        require(raw.startswith((MEASURED/"rows.tsv").read_bytes()),"Changed original Pico ledger")
        printed=(MEASURED/"2026-12-22/pico-2026-12-22-d3y.txt").read_text().splitlines()
        require(printed[0]=="D3Y RP2040 1" and printed[-1]=="D3Y END 092" and
                len(printed)-2==len(latest)==92,"Incomplete D3Y run")
        for i,r in enumerate(latest,1):
            followup(r,i,printed[i])
    def normalized(test,reading):
        if test!="D3T":
            return reading
        idle,force,force_extra,instr,instr_extra=map(int,reading.split())
        require(idle==0 and force_extra-force==instr_extra-instr==1,"Bad D3T controls")
        return force-instr
    totals=Counter(r["evidence"] for r in rows)
    require(totals==dict(inferred=300,published=6,transcribed=4,printout=634+len(latest)),
            "Pico evidence types")
    require(len({(r["probe"],r["row"]) for r in rows})==len(rows),"Duplicate board observation")
    counts={k:Counter(matched=0,different=0,unattended=0,host_only=0,reserved=0,oversized=0,
                      interruptions=0,feedback=0,followup=0) for k in names}
    effects={"Y":"unattended","H":"host_only","R":"reserved","W":"oversized"}
    for r in rows:
        test=r["probe"]
        actual=normalized(test,r["pico"])
        different=[k for k in names if normalized(test,r[k])!=actual]
        require((",".join(different) or "-")==r["different"],"Mismatch list")
        require(r["host_idle"] in (("Y","H","R","W") if different else ("-",)),"Host classification")
        if r["evidence"]=="inferred":
            require(test=="random" and not different,"Inferred result")
            continue
        for k,c in counts.items():
            c["different" if k in different else "matched"]+=1
            if k in different:
                c[effects[r["host_idle"]]]+=1
            c["interruptions"]+=int(k not in different and test=="D3X")
            c["feedback"]+=int(k not in different and test=="D3F2")
            c["followup"]+=int(k not in different and test=="D3Y")
    require(counts["candidate-A"]==counts["main"],"Reference board counts")
    inferred=totals["inferred"]
    combined={k:dict(c,matched=c["matched"]+inferred) for k,c in counts.items()}
    return dict(sha256=sha256(raw).hexdigest(),observations=len(rows)-inferred,excluded=inferred,
                total=len(rows),followup=len(latest),profiles=counts,all_profiles=combined)


def current_measurements():
    """Require the new direct observations for the current decision."""
    board=measurements(MEASURED/"all.tsv")
    require(board["followup"]==92,"Missing D3Y measurements")
    return board


def build(paths,preview=False):
    groups=[group(name,baseline(name)) for name in INPUTS]
    extra=reviewed(paths,preview)
    groups.append(group(extra[0]["variant"].upper(),extra))
    return dict(preview=preview,reference=TAG,main=MAIN,clock_ns=20.833333,
                groups=groups,board=current_measurements())


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("reports",nargs="+",type=Path)
    p.add_argument("--preview",action="store_true",help="Only for preliminary route figures")
    arguments=p.parse_args()
    print(json.dumps(build(arguments.reports,arguments.preview),indent=2))
