# SPDX-License-Identifier: Apache-2.0
"""Compare successive pin placements at a fixed set of cuts. Run with openroad -python."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from cuts import inspect


def history(work):
    root=work/"chip/runs"
    routing=json.loads((HERE/"e1-49-ndr-none.json").read_bytes())
    trial=routing["trials"]["ndr-none"]
    templates=[json.loads((HERE/("e1-49-"+k+"-cuts.json")).read_bytes()) for k in ("ndr-none","resized")]
    frame=templates[0]
    if frame["odb_sha256"]!=trial["output_sha256"]["odb"] or frame["x"]!=list(range(7200,1720800,7200)):
        raise ValueError("Different grid source")
    def database(run,step):
        folder,=(root/run).glob("[0-9]*-openroad-"+step)
        f,=folder.glob("*.odb")
        data=json.loads((folder/"state_out.json").read_bytes())
        if Path(data["odb"])!=f:
            raise ValueError("Database path differs from step output")
        return f
    def digest(f):
        with f.open("rb") as h:
            return file_digest(h,"sha256").hexdigest()
    placed=database("base","detailedplacement")
    if digest(placed)!=routing["placed_sha256"]["odb"] or digest(database("base","repairdesignpostgpl"))!=digest(placed):
        raise ValueError("Different detailed placement")
    stages={}
    for run,step in (("base","globalplacement"), ("base","detailedplacement"),
                     ("ndr-none","cts"), ("ndr-none","resizertimingpostcts")):
        row=inspect(database(run,step),frame)
        stages[step]={k:row[k] for k in ("odb_sha256","nets","cell_pins","top_pins","crossings","peak","at")}
        print(step,row["peak"],row["at"],row["ideal"][0],flush=True)
    for stage,step,check in (("ndr-none","globalrouting",frame),
                             ("ndr-none-post","resizertimingpostgrt",templates[1])):
        if inspect(database(stage,step))!=check:
            raise ValueError("Different route measurement at "+step)
    last=stages["resizertimingpostcts"]
    if last["odb_sha256"]!=trial["input_sha256"]["odb"] or last["crossings"]!=frame["crossings"]:
        raise ValueError("Different pre-route pins")
    return dict(scope="Ordinary spacing. Earlier positions on the first global route grid.",
                frame_sha256=frame["odb_sha256"],positions=stages)


if __name__=="__main__":
    result=history(Path(os.environ["ROUTE_WORK"]))
    with Path(os.environ["ROUTE_HISTORY"]).open("x") as f:
        print(json.dumps(result,separators=(",",":")),file=f)
