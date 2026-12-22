# SPDX-License-Identifier: Apache-2.0
"""Restore missing early header views only on an exact manifest match."""
import argparse
import json
from pathlib import Path
import re
import shutil

from restore import digest, inputs, load, one, require

EXTRA = ("pnl", "vh", "json_h")


def names(hashes):
    result = {}
    for fmt in (*EXTRA, "odb", "nl", "sdc"):
        file, = [Path(key) for key in hashes if key.startswith("final/"+fmt+"/")]
        require(file.parent == Path("final")/fmt, "Unexpected view name")
        require(bool(re.fullmatch(r"[A-Za-z0-9_.]+", file.name)), "Bad filename")
        result[fmt] = file
    return result


def original(work, reports, database, physical):
    """Verify archived ODB and unpowered Verilog before asking any tool to open them."""
    old, variant, _ = inputs(work, reports)
    hashes = load(old/"final-hashes.json")
    files = names(hashes)
    for k in ("nl", "odb", "sdc"):
        source = one(physical if k == "nl" else database, files[k].relative_to("final"))
        require(digest(source) == hashes[str(files[k])], f"Unverified {k}")
    return old, variant, files, hashes


def prepare(work, reports, database, physical):
    _, variant, files, _ = original(work, reports, database, physical)
    if all((database/k/files[k].name).is_file() for k in EXTRA):
        return "intact"
    require(variant in ("fair", "c2", "b1"), "Unexpected missing views")
    require(not any((database/k).exists() for k in EXTRA), "Partial database")
    stage = work/"chip/header-input"
    stage.mkdir()
    shutil.copyfile(one(database, files["odb"].relative_to("final")), stage/"saved.odb")
    (stage/"write.tcl").write_text(
        "read_db header-input/saved.odb\n"
        "write_verilog header-input/netlist.v\n"
        "write_verilog -include_pwr_gnd header-input/powered.v\n")
    return "needed"


def port(work):
    stage = work/"chip/header-input"
    src, = (work/"chip/runs/early").glob("*-yosys-jsonheader/*.h.json")
    with (stage/"port.json").open("x") as f:
        json.dump(dict(metrics={}, json_h=str(src), odb=str(stage/"saved.odb")), f, indent=2)


def finish(work, reports, database, physical):
    old, _, files, hashes = original(work, reports, database, physical)
    stage = work/"chip/header-input"
    require(digest(stage/"saved.odb") == hashes[str(files["odb"])], "Changed database")
    top = work/"chip/runs"
    header, = (top/"early").glob("*-yosys-jsonheader/*.h.json")
    vh, = (top/"port").glob("*-odb-writeverilogheader/*.vh")
    # Yosys includes the absolute source directory in the generated file.
    # Reproduce just that spelling before validating the whole file.
    sta, = old.glob("*-openroad-stapostpnr/state_out.json")
    original_header = load(sta)["json_h"]
    prefix, separator, _ = original_header.partition("/runs/wokwi/")
    require(separator and Path(prefix).is_absolute(), "Unknown source root")
    fixed = stage/"hierarchy.json"
    with fixed.open("xb") as out:
        out.write(header.read_bytes().replace(str(work/"chip").encode(), prefix.encode()))
    rebuilt = dict(nl=stage/"netlist.v", pnl=stage/"powered.v", vh=vh, json_h=fixed)
    verified = {k: digest(p) for k, p in rebuilt.items()}
    for k,v in verified.items():
        require(v == hashes[str(files[k])], f"Rebuilt {k} hash differs from original")
    for k in EXTRA:
        (database/k).mkdir()
        shutil.copyfile(rebuilt[k], database/k/files[k].name)
    record = dict(verified_sha256=verified, regenerated=list(EXTRA), before_source_paths=digest(header))
    with (work/"evidence/headers.json").open("x") as f:
        json.dump(record, f, indent=2)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "port", "finish"))
    for key in ("work", "reports", "database", "physical"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.action == "port":
        port(args.work.resolve())
    else:
        fn = prepare if args.action == "prepare" else finish
        print(fn(args.work.resolve(), args.reports.resolve(), args.database.resolve(), args.physical.resolve()))
