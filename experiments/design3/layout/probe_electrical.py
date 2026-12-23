# SPDX-License-Identifier: Apache-2.0
"""Preserve the real planner's electrical inputs before the temporary probe closes."""
from argparse import ArgumentParser
from contextlib import redirect_stdout
from hashlib import sha256
from importlib.util import module_from_spec,spec_from_file_location
from io import StringIO
import json
from pathlib import Path

from probe_reports import wait_snapshot
from routing.repair_targets import require,targets


STA="09-openroad-stapostpnr"
LENGTHS="05-odb-reportwirelength/wire_lengths.csv"
SCRIPT="468d6d7431dbe4a91b957468a954d5e6e649e981e1e56e4565e8663b846ae7b9"


def collect(root):
    path=Path(STA)/"state_out.json"
    raw=(root/path).read_bytes()
    state=json.loads(raw)
    netlist=Path(state["nl"]).resolve()
    require(netlist.is_relative_to(root) and netlist.name.endswith(".nl.v"),"Unrelated probe netlist")
    checks=sorted((root/STA).glob("nom_*/checks.rpt"))
    require(len(checks)==3,"Incomplete electrical reports")
    return {path:raw,Path(LENGTHS):(root/LENGTHS).read_bytes(),
            Path("final/nl")/netlist.name:netlist.read_bytes(),
            **{f.relative_to(root):f.read_bytes() for f in checks}}


def capture(project):
    post=project.parent
    output=post.with_name(post.name+".electrical")
    require(project.name.endswith("-project-repairrouting") and not output.exists(),"Need one new probe")
    root,=project.glob("tmp*/runs/wokwi")
    wait_snapshot(root)
    captured=collect(root)
    output.mkdir()
    for name,data in captured.items():
        path=output/"runs/wokwi"/name
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    with (output/"inputs.json").open("x") as f:
        print(json.dumps({str(k):sha256(v).hexdigest() for k,v in captured.items()},indent=2),file=f)
    return output


def review(project):
    post=project.parent
    output=post.with_name(post.name+".electrical")
    root=output/"runs/wokwi"
    script=project.parents[2]/"verif/layout/electrical.py"
    require(sha256(script.read_bytes()).hexdigest()==SCRIPT,"Different planner")
    receipt=json.loads((output/"inputs.json").read_bytes())
    files={str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
    require(files==receipt and len(files)==6,"Different captured files")
    name=Path(STA)/"state_out.json"
    raw=(root/name).read_bytes()
    require(raw==(post.with_name(post.name+".probe")/name).read_bytes(),"Different timing probe")
    metrics=json.loads(raw)["metrics"]
    require(metrics==json.loads((project/"trial-metrics.json").read_bytes()),"Different measured metrics")
    spec=spec_from_file_location("frozen_electrical",script)
    electrical=module_from_spec(spec)
    spec.loader.exec_module(electrical)
    text=StringIO()
    with redirect_stdout(text):
        proposed=electrical.explain(output)
    log=text.getvalue()
    expected,_,clocks=targets(log.encode(),metrics)
    require(proposed==expected,"Order differs from planner")
    return dict(inputs=receipt,electrical_sha256=SCRIPT,trace=log,proposed=proposed,
                clock_leaves={k:len(v) for k,v in clocks.items()})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("project",type=Path)
    cli.add_argument("--read",action="store_true")
    args=cli.parse_args()
    project=args.project.resolve()
    if args.read:
        print(json.dumps(review(project),indent=2))
    else:
        print(capture(project))
