# SPDX-License-Identifier: Apache-2.0
"""Query 38 delay gates and 20 endpoints on saved guides. No layout or qualification."""
from argparse import ArgumentParser
import csv
import gzip
import io
import json
from pathlib import Path
import re

from path_window import FAST, SLOW, path_record
from routing import budget, mid

HERE = Path(__file__).resolve().parent/"routing"
PREFIX = "e1-49-hosted-groups8-m1-s7-"
END = {"fast":(FAST,"min"),"slow":(SLOW,"max")}


def queries():
    data = json.loads((HERE/(PREFIX+"paths.json")).read_bytes())
    failure = json.loads((HERE/(PREFIX+"failure.json")).read_bytes())
    mid.require(data["sta"]==failure["timing"]["sta_sha256"],"Different routes")
    gates = sorted(data["delay_use"])
    pins = sorted(data["paths"]["max"])
    mid.require(len(gates)==38 and all(re.fullmatch(r"hold\d+",g) for g in gates),"Expected 38 delay gates")
    mid.require(len(pins)==20 and all(re.fullmatch(r"_\d+_/D",p) for p in pins),"Expected 20 register inputs")
    return dict(delay=gates,register=[p[:-2] for p in pins])


def probe(choice):
    q=queries()
    t=(HERE/"delay_paths.tcl.in").read_text()
    return (t.replace("==DELAY=="," ".join(q["delay"])).replace("==ENDS=="," ".join(q["register"]))
             .replace("==MODE==",END[choice][1]))


def original(choice):
    previous = json.loads(gzip.decompress((HERE/"e1-49-after-clustering.json.gz").read_bytes()))
    mid.require(previous["version"]==mid.VERSION and previous["estimated"],"Wrong timing stage")
    row,=[r for r in previous["rows"] if r["corner"]==END[choice][0]
          and r["views"]["odb"]=="dc7628efe443a12a514d537f2c9957fe760d67c090ac7ce025d018fa3fba1d04"]
    return row


def comparison(reports):
    """Use endpoint keys for estimates and post-repair measurements at different stages."""
    late = json.loads((HERE/(PREFIX+"paths.json")).read_bytes())["paths"]
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(("corner","check","endpoint","estimated_launch","estimated_slack_ns",
                     "estimated_gates","estimated_gate_delay_ns","extracted_launch",
                     "extracted_slack_ns","extracted_gates","extracted_gate_delay_ns","extracted_path"))

    def fields(path):
        if path is None:
            return [""]*4
        return [path["launch"],format(path["slack_ns"],".6f"),len(path["delay_ns"]),
                format(path["total_delay_ns"],".6f")]

    for choice,check in (("slow","setup"),("fast","hold")):
        corner,mode = END[choice]
        for name in queries()["register"]:
            before = reports[choice]["register"][name]
            pin = name+"/D"
            after = late[mode].get(pin)
            mid.require(before["end"]==pin and (after is None or after["end"]==pin),
                        "Mismatched register")
            writer.writerow([corner,check,pin,*fields(before),*fields(after),
                             "reported" if after else "unreported"])
    return out.getvalue().encode()


def measure(reference,run,choice,dest):
    from librelane.common.toolbox import Toolbox
    from librelane.config import Config
    from librelane.state import State
    from librelane.steps import OpenROAD

    cfg=mid.settings(reference,run,choice,False)
    entry,=run.glob("*-openroad-resizertimingpostgrt/state_out.json")
    inputs=mid.read(entry)
    mid.require(budget.inputs(entry.parent)[1]==inputs and all(mid.digest(Path(inputs[k]).read_bytes())==v
                for k,v in original(choice)["views"].items()),"Wrong saved inputs")
    dest.mkdir()
    script=dest/"properties.tcl"
    script.write_text(probe(choice))
    cfg["STA_EXTRA_CORNER_TCL_FILE"]=str(script)
    step=OpenROAD.STAMidPNR
    config,_=Config.load(config_in=cfg,flow_config_vars=step.get_all_config_variables(),
                         design_dir=cfg["DESIGN_DIR"],pdk_root=cfg["PDK_ROOT"],_load_pdk_configs=False)
    trial=step(config=config,state_in=State.loads(entry.read_text()))
    trial.start(toolbox=Toolbox(str(dest/"tmp")),step_dir=str(dest/"sta"))
    mid.require(mid.read(dest/"sta/config.json")==dict(cfg,meta=mid.STEP),"Different step configuration")
    mid.require(mid.read(dest/"sta/state_in.json")==inputs,"Different input state")
    result=mid.read(dest/"sta/state_out.json")
    mid.require(all(result[k]==v for k,v in inputs.items() if k!="metrics"),"Different design views")


def subset(folder,choice):
    folder=folder.resolve()
    mid.require((folder/"properties.tcl").read_text()==probe(choice),"Unrelated timing query")
    cfg=mid.read(folder/"sta/config.json")
    mid.require(cfg["DEFAULT_CORNER"]==END[choice][0] and cfg["meta"]==mid.STEP
                and Path(cfg["STA_EXTRA_CORNER_TCL_FILE"])==folder/"properties.tcl","Wrong probe configuration")
    mid.require(mid.hashes(folder/"sta")==original(choice)["report_sha256"],"Control reports differ")
    source=mid.read(folder/"sta/state_in.json")
    result=mid.read(folder/"sta/state_out.json")
    mid.require(not source.get("spef") and all(result[k]==v for k,v in source.items() if k!="metrics"),
                "Changed views")
    for k,v in mid.read(HERE/(PREFIX+"views.json"))["state_in"].items():
        mid.require(mid.digest(Path(source[k]).read_bytes())==v,"Different source "+k)
    raw=mid.raw(folder/"sta/openroad-stamidpnr.log")
    first=raw.index(b"Routing query:")
    last=b"End register "+queries()["register"][-1].encode()+b"\n"
    trace=raw[first:raw.index(last,first)+len(last)]
    read(trace,choice)
    return trace


def read(trace,choice):
    """Parse the whole window, so missing or duplicate queries never count as measurements."""
    header=b"Routing query: 1 1\nClock query: clk 0 1\n"
    mid.require(trace.startswith(header),"Need global guides, parasitics and one propagated clock")
    rest=trace[len(header):]
    result={}
    for kind,items in queries().items():
        rows={}
        for name in items:
            tag=(kind+" "+name+"\n").encode()
            prefix=b"Begin "+tag
            mid.require(rest.startswith(prefix),"Expected "+kind+" "+name)
            block,sep,rest=rest[len(prefix):].partition(b"End "+tag)
            mid.require(sep and block.count(b"Startpoint: ")==1 and
                        (b"Path Type: "+END[choice][1].encode()+b"\n") in block,"Wrong or missing path")
            record=path_record(block)
            through=name in record["delay_ns"] if kind=="delay" else name+"/D"==record["end"]
            mid.require(through,"Query missed "+name)
            rows[name]=record
        result[kind]=rows
    mid.require(not rest,"Trailing query")
    return result


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("choice",choices=END)
    p.add_argument("folder",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--measure",type=Path,nargs=2,metavar=("REFERENCE","RUN"))
    args=p.parse_args()
    if args.measure:
        measure(*[p.resolve() for p in args.measure],args.choice,args.folder.resolve())
    captured=subset(args.folder,args.choice)
    with args.output.open("xb") as f:
        f.write(gzip.compress(captured,mtime=0))
    print(args.choice,len(captured),mid.digest(captured))
