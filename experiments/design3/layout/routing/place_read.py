# SPDX-License-Identifier: Apache-2.0
"""Read the new placement using the first E1 route's exact horizontal cuts."""
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from cuts import assess,inspect


def totals(row,frame):
    total=[a+b for a,b in zip(row["crossings"]["SIGNAL"],row["crossings"]["CLOCK"],strict=True)]
    data=assess(frame["x"],total,frame["tracks_per_row"])
    if data["peak"]!=row["peak"] or data["at"]!=row["at"] or len(total)!=238:
        raise ValueError("Inconsistent crossing data")
    tracks=data["ideal"][0]["tracks"]
    if tracks!=1100:
        raise ValueError("Unexpected capacity")
    return dict(peak=row["peak"],peak_x=row["at"],above=sum(n>tracks for n in total),
                excess=sum(max(0,n-tracks) for n in total),total=sum(total))


def measured_grid(f,frame):
    """Router feedback leaves a real global grid in the placement database."""
    import odb
    db=odb.dbDatabase.create()
    odb.read_db(db,str(f))
    block=db.getChip().getBlock()
    die=block.getDieArea()
    grid=block.getGCellGrid()
    layer=db.getTech().findRoutingLayer(3)
    if (block.getDbUnitsPerMicron()!=frame["dbu"] or
            (die.xMin(),die.yMin(),die.xMax(),die.yMax())!=(0,0,1724160,710640)):
        raise ValueError("Different scale or die")
    if list(grid.getGridX())!=[0]+frame["x"] or list(grid.getGridY())!=[7200*i for i in range(98)]:
        raise ValueError("Different grid coordinates")
    if any(grid.getCapacity(layer,i,j)!=n for i in range(len(frame["x"])+1)
           for j,n in enumerate(frame["tracks_per_row"])):
        raise ValueError("Different Metal3 tracks")
    if any(i.getPlacementStatus() not in ("PLACED","FIRM") for i in block.getInsts()):
        raise ValueError("Unplaced instance")
    odb.dbDatabase.destroy(db)
    return inspect(f)


def router_feedback(log):
    commands=[s for s in log.splitlines() if s.startswith("+ global_placement ")]
    if len(commands)!=1:
        raise ValueError("Need exactly one placement command")
    cmd=commands[0]
    if cmd.endswith(" -routability_use_grt") and "-initial_place_max_fanout" not in cmd:
        return True
    if cmd.endswith(" -skip_initial_place") and "Mimic placed 31552 movable seeds with one fixed SRAM" in log:
        return False
    if "-routability_use_grt" not in cmd and cmd.endswith(
            (" -initial_place_max_fanout 150"," -initial_place_max_fanout 257")):
        return False
    raise ValueError("Unknown placement diagnostic")


def continuation(folder):
    """Project the three completed placement outputs on the original E1 grid."""
    frame=json.loads((HERE/"e1-49-ndr-none-cuts.json").read_bytes())
    history=json.loads((HERE/"e1-49-cut-history.json").read_bytes())["positions"]
    changes={}
    for name in ("detailedplacement","cts","resizertimingpostcts"):
        step,=folder.glob("*-openroad-"+name)
        path=Path(json.loads((step/"state_out.json").read_bytes())["odb"])
        actual,=step.glob("*.odb")
        if path!=actual.resolve():
            raise ValueError("Different placement step input")
        row=inspect(path,frame)
        print(name,totals(history[name],frame),totals(row,frame),flush=True)
        changes[name]={k:row[k] for k in history[name]}
    with (HERE/"positions.json").open("x") as f:
        print(json.dumps(changes,separators=(",",":")),file=f)


if __name__=="__main__":
    if len(sys.argv)==2 and sys.argv[1]=="--after-clocks":
        continuation(HERE.parent/"ordinary")
        sys.exit(0)
    if len(sys.argv)!=1:
        raise ValueError("Expected just the placement, or --after-clocks")
    frame=json.loads((HERE/"e1-49-ndr-none-cuts.json").read_bytes())
    history=json.loads((HERE/"e1-49-cut-history.json").read_bytes())
    if history["frame_sha256"]!=frame["odb_sha256"]:
        raise ValueError("Wrong reference grid")
    directory,=[*HERE.parent.glob("*-openroad-globalplacement"),
                *HERE.parent.glob("*-mimic-routerplacement")]
    f,=directory.glob("*.odb")
    state=json.loads((directory/"state_out.json").read_bytes())
    if Path(state["odb"])!=f:
        raise ValueError("Different GPL database")
    if directory.name.endswith("-mimic-routerplacement") and router_feedback(
            (directory/"mimic-routerplacement.log").read_text()):
        row=measured_grid(f,frame)
    else:
        row=inspect(f,frame)
    control=totals(history["positions"]["globalplacement"],frame)
    candidate=totals(row,frame)
    print("Reference",control)
    print("Trial",candidate)
    with (HERE/"crossings.json").open("x") as out:
        print(json.dumps(dict(reference=control,trial=candidate,grid=frame["odb_sha256"],
                              measurement=row),separators=(",",":")),file=out)
