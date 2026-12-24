# SPDX-License-Identifier: Apache-2.0
"""Read-only timing estimates on a saved E1 database. Never use them to grade a route."""
from argparse import ArgumentParser
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re


VERSION = "3.1.0.dev4"
PDK = "89d42ee6d2fd9b50b86a1aada6fee6673c3e6008"
STEP = dict(librelane_version=VERSION, step="OpenROAD.STAMidPNR")
CORNERS = ("nom_fast_1p32V_m40C", "nom_slow_1p08V_125C", "nom_typ_1p20V_25C")
TIMING = (("setup", "max"), ("hold", "min"))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(), parse_float=Decimal)


def raw(path):
    if path.is_file():
        return path.read_bytes()
    return gzip.decompress(path.with_name(path.name + ".gz").read_bytes())


def digest(blob):
    return sha256(blob).hexdigest()


def settings(reference, run, choice, query):
    """Retain only variables that belong to the actual dev4 mid-PnR step."""
    template = read(reference / "config.json")
    src = read(run / "resolved.json")
    require(src["meta"]["librelane_version"] == VERSION and template["meta"] == STEP,
            "Need the dev4 mid-PnR step")
    require(src["PDK"] == "ihp-sg13cmos5l" and Path(src["PDK_ROOT"]).name == PDK
            and src["CLOCK_PERIOD"] == Decimal("20.833333") and src["PL_TARGET_DENSITY_PCT"] == 49,
            "Wrong PDK, clock or density")
    varying = {"meta", "DESIGN_DIR", "RT_MIN_LAYER"}
    require(all(src[k] == v for k, v in template.items() if k not in varying),
            "Different control inputs")
    cfg = {k: src[k] for k in template if k != "meta"}
    require(set(cfg["STA_CORNERS"]) == set(CORNERS) and cfg["PNR_CORNERS"] is None
            and cfg["STA_EXTRA_CORNER_TCL_FILE"] is None, "Unexpected corner configuration")
    cfg["DEFAULT_CORNER"], = [name for name in CORNERS if name.startswith("nom_" + choice + "_")]
    if query:
        cfg["STA_EXTRA_CORNER_TCL_FILE"] = str(Path(__file__).with_name("properties.tcl").resolve())
    return cfg


def hashes(folder):
    # Hash the report bytes even if one saved copy has since been compressed.
    files = [p.name.removesuffix(".gz") for p in folder.iterdir()
             if p.name.endswith((".rpt", ".rpt.gz"))]
    require(len(files) == len(set(files)) == 15, "Missing or repeated report")
    return {name: digest(raw(folder / name)) for name in sorted(files)}


def compare(left, right):
    a, b = hashes(left), hashes(right)
    require(a == b, "Different reports")
    print(len(a), "reports match byte for byte")


def measure(reference, run, choice, out, query):
    from librelane.common.toolbox import Toolbox
    from librelane.config import Config
    from librelane.state import State
    from librelane.steps import OpenROAD

    cfg = settings(reference, run, choice, query)
    entry, = run.glob("*-openroad-resizertimingpostgrt/state_out.json")
    data = read(entry)
    require(not data.get("spef"), "Expected an estimate before extraction")
    if run == reference.parent:
        require(data == read(reference / "state_in.json"), "Different reference state")
    step = OpenROAD.STAMidPNR
    config, _ = Config.load(config_in=cfg, flow_config_vars=step.get_all_config_variables(),
                            design_dir=cfg["DESIGN_DIR"], pdk_root=cfg["PDK_ROOT"],
                            _load_pdk_configs=False)
    trial = step(config=config, state_in=State.loads(entry.read_text()))
    out.mkdir()
    target = out / "sta"
    trial.start(toolbox=Toolbox(str(out / "tmp")), step_dir=str(target))
    require(read(target / "config.json") == dict(cfg, meta=STEP), "Different step configuration")
    require(read(target / "state_in.json") == data, "Changed input")
    result = read(target / "state_out.json")
    require(all(result[k] == v for k, v in data.items() if k != "metrics"), "Changed views")
    if run == reference.parent and choice == "typ":
        compare(reference, target)


def unloaded(checks, netlist):
    """Match the full list of unannotated drivers with the actual unconnected outputs."""
    found, = re.findall(r"Found (\d+) unannotated drivers\.\n", checks)
    section = checks.split(f"Found {found} unannotated drivers.\n")[1]
    lines, marker, _ = section.partition("Found 0 partially unannotated drivers.")
    require(marker, "Partially unannotated drivers")
    actual = lines.split()
    # Each of these CTS load cells has only an input in the flattened netlist.
    expected = ["ena"]
    require(len(re.findall(r"\bena\b", netlist)) == 2 and " input ena;" in netlist,
            "Unexpected connection on ena")
    for kind, name in re.findall(r"^ sg13cmos5l_(buf|inv)_\d+ (clkload\d+) \(\.A\([^)]+\)\);$",
                                 netlist, re.M):
        expected.append(name + ("/X" if kind == "buf" else "/Y"))
    require(len(actual) == int(found) and sorted(actual) == sorted(expected),
            "An unannotated driver has a load or is unknown")
    return len(actual)


def path_table(text, mode):
    """Keep each reported pin, including the cell type used by the delay planner."""
    pins = {}
    for path in text.split("Startpoint: ")[1:]:
        body, end, _ = path.partition("data arrival time")
        require(end and f"\nPath Type: {mode}\n" in body, "Incomplete path")
        pin, cell = body.rstrip().splitlines()[-2].split()[-2:]
        require(cell.startswith("(") and cell.endswith(")") and pin not in pins,
                "Repeated pin or missing cell")
        value, = re.findall(r"^\s*([-+]?\d+\.\d+)\s+slack \((?:MET|VIOLATED)\)", path, re.M)
        pins[pin] = [float(value), cell[1:-1]]
    require(len(pins) == 2000 and text.count("\nPath Group: clk\n") == 1000
            and text.count("\nPath Group: asynchronous\n") == 1000,
            "Expected two groups of 1,000 printed endpoints")
    return pins


def collect(folder):
    path = folder / "sta"
    cfg = read(path / "config.json")
    corner = cfg["DEFAULT_CORNER"]
    require(cfg["meta"] == STEP and corner in CORNERS and Path(cfg["PDK_ROOT"]).name == PDK,
            "Wrong timing inputs")
    source = read(path / "state_in.json")
    result = read(path / "state_out.json")
    require(not source.get("spef") and all(result[k] == v for k, v in source.items() if k != "metrics"),
            "Expected an unchanged database without SPEF")
    inputs = {key: digest(Path(source[key]).read_bytes()) for key in ("odb", "nl", "sdc")}
    checks = raw(path / "checks.rpt").decode()
    header = " report_check_types -max_slew -max_cap -max_fanout -violators\n"
    end = f"Writing metric design__max_cap_violation__count__corner:{corner}: "
    require(checks.count(header) == checks.count(end) == 1, "Missing electrical section")
    section = checks[checks.index(header):checks.index("\n", checks.index(end))+1]
    count = unloaded(section, Path(source["nl"]).read_text())
    metrics = read(path / "or_metrics_out.json")
    # Never use all the corners in the cumulative output state.
    require({k.split("__corner:")[1] for k in metrics if "__corner:" in k} == {corner},
            "Mixed corner measurements")
    keys = [f"design__max_{k}_violation__count" for k in ("fanout", "cap", "slew")]
    paths = {}
    reports = {"electrical": section, "clock": raw(path / "clock.rpt").decode(),
               "unpropagated": raw(path / "unpropagated.rpt").decode()}
    for arc, mode in TIMING:
        keys.extend((f"timing__{arc}__ws", f"clock__skew__worst_{arc}"))
        for prefix in ("ws", "skew"):
            name = f"{prefix}.{mode}.rpt"
            reports[name] = raw(path / name).decode()
        text = raw(path / f"{mode}.rpt").decode()
        reports[mode] = "Startpoint: " + text.split("Startpoint: ")[1].rstrip() + "\n"
        paths[mode] = path_table(text, mode)
    table = {}
    for key in keys:
        metric = key + "__corner:" + corner
        require(metrics[metric] == result["metrics"][metric], "Step metric changed")
        table[key] = float(metrics[metric])
    log = raw(path / "openroad-stamidpnr.log").decode()
    libraries = re.findall(r"Reading timing library for the '([^']+)' corner at '([^']+)'", log)
    require(len(libraries) == 3 and all(name == corner for name, _ in libraries), "Wrong libraries")
    require("Reading OpenROAD database at '" + source["odb"] + "'" in log and
            "Reading design constraints file at '" + cfg["FALLBACK_SDC"] + "'" in log, "Wrong inputs")
    info = dict(views=inputs, corner=corner, unloaded=count, metrics=table, reports=reports, paths=paths,
                sdc=digest(Path(cfg["FALLBACK_SDC"]).read_bytes()),
                libraries={Path(lib).name: digest(Path(lib).read_bytes()) for _, lib in libraries},
                report_sha256=hashes(path))
    short = {k[:-2] for k, (t, _) in paths["min"].items() if k.endswith("/D") and t < .15}
    if short:
        nl = Path(source["nl"]).read_text()
        info["short"] = {name: entry for entry, name in re.findall(
            r"^( sg13cmos5l_dfrbpq_1 (_\d+_) \(.*?\);)", nl, re.M | re.S) if name in short}
        require(set(info["short"]) == short, "Missing short path endpoint")
    if cfg["STA_EXTRA_CORNER_TCL_FILE"]:
        info["query"] = log[log.index("Routing query:"):log.index("End electrical limits\n")]
    return info


def join(rows):
    measurements = [r.copy() for r in rows if "query" not in r]
    keys = {(r["views"]["odb"], r["corner"]) for r in measurements}
    require(len(measurements) == len(keys), "Repeated input and corner")
    for r in rows:
        if "query" not in r:
            continue
        base = {k: v for k, v in r.items() if k != "query"}
        require(base in measurements, "No identical control for the extra query")
        ordinary = measurements[measurements.index(base)]
        ordinary["query"] = r["query"]
        ordinary["replayed_sha256"] = r["report_sha256"]
    return dict(version=VERSION, pdk=PDK, estimated=True, rows=measurements)


def main():
    parser = ArgumentParser(description=__doc__)
    p = parser.add_subparsers(dest="command", required=True)
    m = p.add_parser("run")
    m.add_argument("reference", type=Path)
    m.add_argument("run", type=Path)
    m.add_argument("choice", choices=("slow", "typ", "fast"))
    m.add_argument("out", type=Path)
    m.add_argument("--query", action="store_true")
    s = p.add_parser("save")
    s.add_argument("out", type=Path)
    s.add_argument("folders", type=Path, nargs="+")
    a = parser.parse_args()
    if a.command == "run":
        measure(a.reference.resolve(), a.run.resolve(), a.choice, a.out.resolve(), a.query)
    else:
        rows = [collect(folder) for folder in a.folders]
        record = join(rows)
        with a.out.open("xb") as out:
            out.write(gzip.compress(json.dumps(record, sort_keys=True).encode(), mtime=0))


if __name__ == "__main__":
    main()
