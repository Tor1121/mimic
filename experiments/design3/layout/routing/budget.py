# SPDX-License-Identifier: Apache-2.0
"""Reprice the saved global guides in memory. No placement, routing or design outputs."""
from argparse import ArgumentParser
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

if __package__:
    from . import mid
else:
    import mid

HERE = Path(__file__).resolve().parent
TAG = "e1-49-hosted-groups8-m1-s7-"
QUERIES = {
    "count":"82855119e3c51bb185d4f8925073c6d52fdc91da7929c11fe6d60510d25a3428",
    "1.2":"4eefa8f07ff3ba862da54be61d4585242d1743793827c7eff1827123ae22f897",
    "3.2":"4eefa8f07ff3ba862da54be61d4585242d1743793827c7eff1827123ae22f897",
}


def inputs(base):
    template = mid.read(base/"config.json")
    actual = mid.read(base.parent/"resolved.json")
    mid.require(template["meta"]==dict(librelane_version=mid.VERSION,
                step="OpenROAD.ResizerTimingPostGRT"), "Wrong step")
    cfg = {k:v for k,v in template.items() if k!="meta"}
    mid.require(all(actual[k]==v for k,v in cfg.items()) and
                actual["PL_TARGET_DENSITY_PCT"]==49 and actual["CTS_SINK_CLUSTERING_SIZE"]==7 and
                actual["CTS_APPLY_NDR"]=="none" and actual["RUN_ANTENNA_REPAIR"] and
                cfg["GRT_RESIZER_SETUP_SLACK_MARGIN"]==Decimal("1.2") and
                cfg["GRT_RESIZER_HOLD_SLACK_MARGIN"]==Decimal(".25") and
                not cfg["GRT_RESIZER_ALLOW_SETUP_VIOS"] and not cfg["GRT_RESIZER_FIX_HOLD_FIRST"] and
                cfg["CLOCK_PERIOD"]==Decimal("20.833333") and
                cfg["STA_CORNERS"]==list(mid.CORNERS) and cfg["PNR_CORNERS"] is None and
                Path(cfg["PDK_ROOT"]).name==mid.PDK, "Wrong control")
    state = mid.read(base/"state_out.json")
    hashes = mid.read(HERE/(TAG+"views.json"))["state_in"]
    for name,value in hashes.items():
        mid.require(sha256(Path(state[name]).read_bytes()).hexdigest()==value, "Wrong input "+name)
    mid.require(not state.get("spef"), "Need an unextracted control")
    return cfg,state


def targets():
    pins = sorted(mid.read(HERE/(TAG+"paths.json"))["paths"]["max"])
    mid.require(len(pins)==20 and all(re.fullmatch(r"_\d+_/D",p) for p in pins), "Wrong target pins")
    return pins


def commands(native,choice):
    head = native[native.index("source $::env(SCRIPTS_DIR)/openroad/common/io.tcl"):native.index("# (Re-)GRT")]
    query = (HERE/"budget.tcl.in").read_text().replace("==PINS=="," ".join(targets()))
    script = head+query
    if choice!="count":
        resize = native[native.index("# Resize\n"):native.index("# Re-DPL")]
        script += resize+"\nwindow_read after\n"
    mid.require(mid.digest(script.encode())==QUERIES[choice], "Different native commands")
    return script


def measure(base,choice,work):
    from librelane.common import get_script_dir
    from librelane.common.toolbox import Toolbox
    from librelane.config import Config
    from librelane.state import State
    from librelane.steps import OpenROAD

    cfg,data = inputs(base)
    if choice!="count":
        cfg["GRT_RESIZER_SETUP_SLACK_MARGIN"] = Decimal(choice)
    work.mkdir()
    native = Path(get_script_dir())/"openroad"/"rsz_timing_postgrt.tcl"
    query = work/"query.tcl"
    query.write_text(commands(native.read_text(),choice))

    class MeasureBudget(OpenROAD.ResizerTimingPostGRT):
        id = "Mimic.MeasureBudget"
        name = "Read-only guide estimate"
        outputs = []

        def get_script_path(self):
            return str(query)

    config,_ = Config.load(config_in=cfg, flow_config_vars=MeasureBudget.get_all_config_variables(),
                           design_dir=cfg["DESIGN_DIR"], pdk_root=cfg["PDK_ROOT"], _load_pdk_configs=False)
    step = MeasureBudget(config=config, state_in=State.loads((base/"state_out.json").read_text()))
    step.start(toolbox=Toolbox(str(work/"tmp")),step_dir=str(work/"measure"))
    mid.require(inputs(base)[1]==data, "Changed source views")


def capture(base,choice,work):
    folder = work/"measure"
    cfg,data = inputs(base)
    if choice!="count":
        cfg["GRT_RESIZER_SETUP_SLACK_MARGIN"] = Decimal(choice)
    meta = dict(librelane_version=mid.VERSION,step="Mimic.MeasureBudget")
    mid.require(mid.digest((work/"query.tcl").read_bytes())==QUERIES[choice] and
                mid.read(folder/"config.json")==dict(cfg,meta=meta), "Different probe")
    for stage in ("state_in","state_out"):
        row=mid.read(folder/(stage+".json"))
        mid.require(all(row[k]==v for k,v in data.items() if k!="metrics"), "Changed views")
    log = (folder/"mimic-measurebudget.log").read_bytes()
    libraries = re.findall(r"Reading timing library for the '([^']+)' corner at '([^']+)'", log.decode())
    mid.require(len(libraries)==9 and
                re.findall(r"^Reading timing models for corner (\S+)…$",log.decode(),re.M)==list(mid.CORNERS)
                and log.count(b"Window begin before\n")==1, "Wrong corners")
    control = json.loads(mid.raw(HERE/"e1-49-after-clustering.json"))
    odb = mid.read(HERE/(TAG+"views.json"))["state_in"]["odb"]
    for corner in mid.CORNERS:
        row, = [v for v in control["rows"] if v["corner"]==corner and v["views"]["odb"]==odb]
        found = {Path(lib).name:mid.digest(Path(lib).read_bytes()) for c,lib in libraries if c==corner}
        mid.require(row["libraries"]==found, "Different timing libraries")
    mid.require(f"Reading OpenROAD database at '{data['odb']}'" in log.decode() and
                f"Reading design constraints file at '{cfg['FALLBACK_SDC']}'" in log.decode(), "Wrong inputs")
    return log[log.index(b"Window begin before\n"):]


def sites(raw, widths):
    """Use the changes in instance counts. A buffer can be inserted and then resized."""
    counts = []
    for line in raw.decode().splitlines():
        if line.startswith("Cells "):
            pairs = line.split()[1:]
            mid.require(len(pairs)==2*len(set(pairs[::2])), "Malformed cell counts")
            counts.append(Counter({k:int(n) for k,n in zip(pairs[::2],pairs[1::2])}))
    before,after = counts
    after.subtract(before)
    return sum(n*widths[k] for k,n in after.items() if n)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path,help="Saved OpenROAD.ResizerTimingPostGRT step")
    p.add_argument("choice",choices=QUERIES)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--measure",action="store_true",help="Run the probe in a new directory first")
    a = p.parse_args()
    if a.measure:
        measure(a.base.resolve(),a.choice,a.work.resolve())
    raw = capture(a.base,a.choice,a.work)
    if a.choice!="count":
        import repair_cells as cells
        lef, = mid.read(a.base/"config.json")["CELL_LEFS"]
        print("Extra cell area in square micrometres", cells.SITE*sites(raw,cells.sizes(Path(lef))))
    with a.out.open("xb") as f:
        f.write(gzip.compress(raw,mtime=0))
    print(a.choice,len(raw),mid.digest(raw))
