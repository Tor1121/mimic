# SPDX-License-Identifier: Apache-2.0
"""Invoke only the rc1 pin access and guide loading phases. No track assignment or routing."""
from collections import Counter
import json
from pathlib import Path
import runpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from all_guides import DATABASE, ORIGINAL, TARGET, check, digest, file_hash, rows_of


def inventory(block):
    table = {}
    counts = Counter()
    for net in block.getNets():
        name = net.getName()
        check(name not in table, "Duplicate net")
        kind = net.getSigType()
        ts = sorted((t.getInst().getName(),t.getMTerm().getName()) for t in net.getITerms())
        ports = sorted(p.getName() for p in net.getBTerms())
        rows = rows_of(net)
        wired = bool(net.getWire())
        table[name] = digest((kind, bool(net.isSpecial()), ts, ports, rows, wired))
        counts["nets"] += 1
        counts["wires"] += int(wired)
        counts["guides"] += len(rows)
        counts["target"] += len(rows) if name==TARGET else 0
        if rows:
            counts["guided"] += 1
            counts["guided_pins"] += len(ts)+len(ports)
        elif kind in ("GROUND","POWER") and net.isSpecial():
            counts["separate_supply"] += 1
        elif len(ts)+len(ports)<2:
            counts["unused"] += 1
        else:
            raise ValueError("No guides on multi-terminal net "+name)
    check(len(table)==43886,"Missing nets")
    return dict(counts=counts, inventory=digest(table))


def main(saved,code,mode,out,apply=None):
    import openroad
    import drt
    partial = saved/"partial"
    cfg = json.loads((saved/"reports/evidence/resolved.json").read_text())
    info = json.loads((partial/"views.json").read_text())["odb"]
    db = partial/"odb"/Path(info["file"]).name
    check(file_hash(db)==DATABASE==info["sha256"] and file_hash(code)==ORIGINAL,"Wrong input")
    check(mode in ("control","planned"), "Unknown operation")
    layers = [cfg["RT_MIN_LAYER"],cfg["RT_MAX_LAYER"]]
    clocks = [cfg.get("RT_CLOCK_MIN_LAYER") or layers[0],cfg.get("RT_CLOCK_MAX_LAYER") or layers[1]]
    check(layers==["Metal2","Metal4"] and all(c in ("Metal2","Metal3","Metal4") for c in clocks),
          "Unexpected routing layers")
    check(cfg["OPENROAD_THREADS"]==5 and cfg["DRT_OPT_ITERS"]==60,"Wrong build")
    tech = openroad.Tech()
    design = openroad.Design(tech)
    design.readDb(str(db))
    block = tech.getDB().getChip().getBlock()
    if mode=="planned":
        (apply or runpy.run_path(str(code))["detour"])(block)
    data = inventory(block)
    counts = data["counts"]
    check(counts["target"]==(95 if mode=="control" else 97),"Wrong control")
    if mode=="control":
        check(counts["guides"]==514833,"Unexpected starting guide count")
    data.update(mode=mode, database=DATABASE, planner=ORIGINAL if mode=="planned" else None,
                layers=layers, clocks=clocks)
    print("NATIVE INPUT",json.dumps(data),flush=True)
    design.evalTclString("set_routing_layers -signal "+"-".join(layers)+" -clock "+"-".join(clocks))
    router = design.getTritonRoute()
    params = drt.ParamStruct()
    params.enableViaGen = True
    params.drouteEndIter = cfg["DRT_OPT_ITERS"]
    params.orSeed = 42
    params.verbose = 1
    params.doPa = True
    params.saveGuideUpdates = False
    params.num_threads = cfg["OPENROAD_THREADS"]
    router.setParams(params)
    router.pinAccess()
    print("NATIVE GUIDE START",mode,flush=True)
    ok = router.initGuide()
    check(ok,"No guides loaded")
    check(mode=="planned","Control unexpectedly passed")
    after = inventory(block)
    check(data["inventory"]==after["inventory"] and counts==after["counts"],
          "Guide loading changed nets, guides or wire presence")
    check(file_hash(db)==DATABASE, "Changed input")
    print("NATIVE GUIDE PASS",json.dumps(data),flush=True)
    (out/"native.json").write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
