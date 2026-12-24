# SPDX-License-Identifier: Apache-2.0
"""Recreate the final delay files from the same checked views and nominal SPEF."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
import shutil

CORNERS=("nom_slow_1p08V_125C","nom_typ_1p20V_25C","nom_fast_1p32V_m40C")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as f:
        return file_digest(f,"sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def one(root, pattern):
    path,=root.glob(pattern)
    return path


def source(work, reports):
    archive=load(one(reports,"**/final-hashes.json"))
    proof=load(work/"evidence/verified.json")
    chip=work/"chip"
    original=chip/"runs/wokwi"
    inputs={}
    for view in ("nl","sdc","def","odb","pnl","vh","json_h"):
        if view in ("pnl","vh","json_h") and view not in proof["verified_sha256"]:
            continue
        path=one(original,"final/"+view+"/*")
        require(sha(path)==proof["verified_sha256"][view]==archive[str(path.relative_to(original))],
                "wrong input "+view)
        inputs[view]=str(path)
    require(sha(one(original,"*-openroad-stapostpnr/state_out.json"))==proof["corners"]["sta_sha256"],
            "wrong original timing")
    require(proof["clock_ns"]==20.833333,"wrong clock")
    return archive, proof, inputs


def inputs(work, reports, parasitics, dest):
    archive, proof, views=source(work,reports)
    spef=one(parasitics,"**/*.spef")
    step=one(work/"chip/runs/wokwi","*-openroad-stapostpnr")
    (prior,)=load(step/"state_in.json")["spef"].items()
    require(prior[0]=="nom_*" and Path(prior[1]).name==spef.name,"different SPEF in STA")
    key="final/spef/nom/"+spef.name
    require(sha(spef)==archive[key],"different parasitics")
    dest.mkdir()
    shutil.copyfile(spef,dest/spef.name)
    # Start with no legacy timing metrics, delay file or liberty output.
    views.update(spef={"nom_*":str(dest/spef.name)},metrics={})
    (dest/"state.json").write_text(json.dumps(views,indent=2)+"\n")


def check(work, reports, dest, fresh):
    archive, proof, views=source(work,reports)
    state=load(dest/"state.json")
    require(state==dict(views,spef=state["spef"],metrics={}),"initial state changed")
    source_file=one(dest,"*.spef")
    require(state["spef"]=={"nom_*":str(source_file)} and
            sha(source_file)==archive["final/spef/nom/"+source_file.name],"different SPEF")
    new=load(one(fresh,"*-openroad-stapostpnr/state_out.json"))
    old=load(one(work/"chip/runs/wokwi","*-openroad-stapostpnr/state_out.json"))
    require(new["spef"]==state["spef"] and all(new[k]==v for k,v in views.items()),"STA inputs changed")
    facts={"variant":proof["variant"],"source":proof["source"],"initial":proof["initial"],
           "views":proof["verified_sha256"],"spef":sha(source_file),"corners":{}}
    for corner in CORNERS:
        timing={}
        for arc in ("setup","hold"):
            k=f"timing__{arc}__ws__corner:{corner}"
            value=new["metrics"][k]
            require(value==old["metrics"][k]==proof["corners"][corner][arc+"_ns"],"slack changed "+k)
            timing[arc+"_ns"]=value
            for category in ("","_r2r"):
                violate=f"timing__{arc}{category}_vio__count__corner:{corner}"
                require(new["metrics"][violate]==old["metrics"][violate]==0,"timing violation")
        path=one(fresh,"final/sdf/"+corner+"/*.sdf")
        fingerprint=sha(path)
        require(fingerprint==sha(Path(new["sdf"][corner])),"unexpected output")
        key=str(path.relative_to(fresh))
        require(Path(old["sdf"][corner]).name==path.name,"wrong corner")
        facts["corners"][corner]=dict(**timing,sdf=fingerprint,original=archive[key],
                                      same_file=fingerprint==archive[key])
    return facts


def original(work, reports, spef, folder):
    """Use the archived delay files only when all three match the final manifest."""
    archive,proof,views=source(work,reports)
    source_file=one(spef,"**/*.spef")
    require(sha(source_file)==archive["final/spef/nom/"+source_file.name],"different SPEF")
    facts={"variant":proof["variant"],"source":proof["source"],"initial":proof["initial"],
           "views":proof["verified_sha256"],"spef":sha(source_file),"corners":{}}
    for corner in CORNERS:
        path=one(folder,"**/"+corner+"/*.sdf")
        checksum=archive["final/sdf/"+corner+"/"+path.name]
        require(sha(path)==checksum,"different delay file")
        timing=proof["corners"][corner]
        facts["corners"][corner]=dict(setup_ns=timing["setup_ns"],hold_ns=timing["hold_ns"],
                                      sdf=checksum,original=checksum,same_file=True)
    return facts


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["prepare","check","original"])
    p.add_argument("work",type=Path)
    p.add_argument("reports",type=Path)
    p.add_argument("spef",type=Path)
    p.add_argument("--tag",default="delay-files")
    p.add_argument("--delays",type=Path)
    opts=p.parse_args()
    work=opts.work.resolve()
    reports=opts.reports.resolve()
    dest=work/"chip"/(opts.tag+"-in")
    if opts.action=="prepare":
        inputs(work,reports,opts.spef,dest)
    elif opts.action=="original":
        require(opts.delays is not None,"need delay archive")
        print(json.dumps(original(work,reports,opts.spef,opts.delays),indent=2))
    else:
        print(json.dumps(check(work,reports,dest,work/"chip/runs"/opts.tag),indent=2))
