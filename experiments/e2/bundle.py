# SPDX-License-Identifier: Apache-2.0
"""Pack a reviewed local layout or check a ZIP against an independent SHA-256."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def gather(work):
    from physical import load, review
    receipt = review(work)
    meta = work / "evidence"
    chip = work / "chip"
    run = chip / "runs/wokwi"
    need(receipt == load(meta / "e2.json"), "Changed route")
    files = {}

    def add(key, path):
        need(key not in files and path.is_file() and path.resolve().is_relative_to(work), key)
        files[key] = path

    # The four files in layout/ are exactly the inputs read by the ten prechecks.
    for path in (chip/"submission").iterdir():
        add("layout/" + path.name, path)
    top = load(run / "resolved.json")["DESIGN_NAME"]
    need(set(files) == {"layout/info.yaml", *(f"layout/{top}.{s}" for s in ("gds", "lef", "v"))},
         "Unexpected submission contents")
    for name in ("identity.json", "guide_api.json", "sta_api.json", "leaf.json", "stage.txt", "source.sha256",
                 "before-clock.json", "config_merged.json",
                 "image.txt", "selection.txt", "pdk.txt", "toolchain.json", "kit.json", "flow-inputs.json",
                 "start", "end", "exit.code", "collection.json", "final-hashes.json", "timed-hashes.json",
                 "verified.json", "measure.json", "repair.json", "corners.json", "grid.json", "grid.log",
                 "power.json", "completion.json", "overlaps.log", "e2.json", "precheck/results.xml",
                 "precheck/names.json", "precheck/precheck.log", "precheck/submission.sha256",
                 "physical/latches.log", "physical/boxes.log", "physical/rules.json", "physical/drc.magic.rpt",
                 "physical/magic-drc.log", "physical/map.log", "physical/supply.log", "physical/feedback.txt"):
        add("evidence/" + name, meta / name)
    if (meta / "dev4.json").exists():
        add("evidence/dev4.json", meta / "dev4.json")
    if (meta / "signal-m1.json").exists():
        add("evidence/signal-m1.json", meta / "signal-m1.json")
    if (meta/"resume47").exists():
        add("evidence/resume47", meta/"resume47")
        add("evidence/guide-readback.json", chip/"guides.json")
        for name in ("evidence/end", "evidence/exit.code", "run/resolved.json",
                     "run/47-project-repairrouting/guides/mimic-avoidsram.log"):
            add("evidence/before-api/" + name, work/"before-api"/name)
    if "hold_pass" in receipt:
        for name in ("selection.json", "compare.json", "reserve-pins.txt", "reserve.json", "placement/original.json"):
            add("evidence/" + name, meta / name)
    else:
        grt, = run.glob("*-openroad-globalrouting")
        for name in ("openroad-globalrouting.log", "runtime.txt"):
            add(f"route/{grt.name}/{name}", grt / name)
    for name in ("resolved.json", "final/metrics.json"):
        add("route/" + name, run / name)
    # Keep the complete timed design, including the database and parasitics.
    for key in ("def", "odb", "sdc", "pnl", "vh", "json_h", "spef", "sdf"):
        paths = [p for p in (run / "final" / key).rglob("*") if p.is_file()]
        need(paths, "Missing final " + key)
        for p in paths:
            add("route/" + p.relative_to(run).as_posix(), p)
    for pattern in ("*-openroad-stapostpnr/*/summary.rpt", "*-openroad-stapostpnr/*/ws.*.rpt",
                    "*-openroad-stapostpnr/*/skew.*.rpt", "*-openroad-stapostpnr/*/clock.rpt",
                    "*-openroad-stapostpnr/*/sta.log",
                    "[0-9]*-*/config.json",
                    "*-openroad-stapostpnr/*/filter_unannotated.log", "*-magic-spiceextraction/cif_scale.txt",
                    "*-openroad-irdropreport/irdrop.rpt", "*-netgen-lvs/reports/lvs.netgen.rpt",
                    "*-netgen-lvs/reports/lvs.netgen.json", "*-openroad-checkantennas-1/*.log",
                    "[0-9]*-*/state_in.json", "[0-9]*-*/state_out.json"):
        paths = list(run.glob(pattern))
        need(paths, "Missing report " + pattern)
        for p in paths:
            add("route/" + p.relative_to(run).as_posix(), p)
    for p in (meta / "repeat-grid").rglob("*"):
        if p.is_file():
            add("evidence/" + p.relative_to(meta).as_posix(), p)
    return files


def archive(path, files):
    sha = {k: digest(v) for k, v in sorted(files.items())}
    with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=5) as out:
        for name in sha:
            out.write(files[name], name)
        out.writestr("SHA256SUMS", "".join(f"{value}  {key}\n" for key, value in sha.items()))
    return sha


def read(path, expected):
    need(digest(path) == expected, "Different ZIP")
    with ZipFile(path) as z:
        names = z.namelist()
        need(len(names) == len(set(names)) and names.count("SHA256SUMS") == 1, "Duplicate or missing entries")
        lines = z.read("SHA256SUMS").decode().splitlines()
        table = {}
        for line in lines:
            value, key = line.split("  ", 1)
            p = PurePosixPath(key)
            need(key and key == str(p) and not p.is_absolute() and ".." not in p.parts and
                 "\\" not in key and key not in table and key != "SHA256SUMS", "Invalid path")
            table[key] = value
        need(set(table) == set(names) - {"SHA256SUMS"}, "Manifest mismatch")
        for name, fingerprint in table.items():
            with z.open(name) as stream:
                need(file_digest(stream, "sha256").hexdigest() == fingerprint, "Damaged file " + name)
        return table


def verify_clock(data, resolved, metrics, hashes):
    policy = data["clock_rule"]
    need(policy in ({"CTS_APPLY_NDR": "none", "GRT_OVERFLOW_ITERS": 50},
                    {"CTS_APPLY_NDR": "half", "GRT_OVERFLOW_ITERS": 5}) and
         all(resolved[k] == v for k, v in policy.items()) and
         policy == data["initial_global_route"]["settings"], "Clock settings")
    need(len(data["path_skew"]) == 3, "Clock corners")
    for corner, record in data["path_skew"].items():
        need(set(record["sha256"]) == {"sta.log", "clock.rpt", "skew.min.rpt", "skew.max.rpt"},
             "Missing skew report")
        for name, expected in record["sha256"].items():
            key, = [k for k in hashes if k.endswith("-openroad-stapostpnr/" + corner + "/" + name)]
            need(hashes[key] == expected, "Different skew report")
        for mode in ("setup", "hold"):
            need(metrics[f"clock__skew__worst_{mode}__corner:{corner}"] == record[mode+"_ns"],
                 "Different skew metric")


def verify_layout(path, hashes):
    """Reopen the actual archive, including the files that went through precheck."""
    with ZipFile(path) as z:
        data = json.loads(z.read("evidence/e2.json"))
        final = json.loads(z.read("evidence/final-hashes.json"))
        inputs = json.loads(z.read("evidence/verified.json"))
        need(all(data[k] == v for k, v in inputs.items()), "Different verified views")
        design = json.loads(z.read("evidence/identity.json"))
        adapter = json.loads(z.read("evidence/guide_api.json"))
        timing = json.loads(z.read("evidence/sta_api.json"))
        leaf = json.loads(z.read("evidence/leaf.json"))
        current = leaf
        if "evidence/dev4.json" in hashes:
            current = json.loads(z.read("evidence/dev4.json"))
            need(current == json.loads(Path(__file__).with_name("dev4.json").read_bytes()) and
                 leaf["layer"][2] == current["parent"], "Different dev4 changes")
        need(design["src"] == data["src"] and design["layers"][-1][2] == adapter["parent"] and
             adapter["layer"][2] == timing["parent"] and timing["layer"][2] == leaf["parent"] and
             current["layer"][2] == data["staged_tree"] and current["src"] == data["source"],
             "Different staged chip")
        verify_clock(data, json.loads(z.read("route/resolved.json")),
                     json.loads(z.read("route/final/metrics.json")), hashes)
        if "signal_layers" in data or "evidence/signal-m1.json" in hashes:
            import clock_rule
            layers = clock_rule.STANDARD
            if "evidence/signal-m1.json" in hashes:
                layers = clock_rule.SIGNAL_M1
                need(json.loads(z.read("evidence/signal-m1.json")) == {"CTS_APPLY_NDR": "none", **layers}
                     and data["clock_rule"]["CTS_APPLY_NDR"] == "none", "Metal1 clock settings")
            config = json.loads(z.read("route/resolved.json"))
            need(data["signal_layers"] == layers == {k: config[k] for k in layers}, "Route layers")
        need(data["extraction"]["feedback_sha256"] == hashes["evidence/physical/feedback.txt"],
             "Changed overlap feedback")
        need(data["results_sha256"] == hashes["evidence/precheck/results.xml"], "Precheck changed")
        need(len(set(data["prechecks"])) == 10, "Incomplete prechecks")
        for kind, sha in data["verified_sha256"].items():
            if kind in ("gds", "nl", "lef"):
                suffix = ".v" if kind == "nl" else "." + kind
                key, = [k for k in hashes if k.startswith("layout/") and k.endswith(suffix)]
            else:
                key, = [k for k in hashes if k.startswith("route/final/" + kind + "/")]
            need(hashes[key] == sha, "Changed layout " + kind)
        for k, v in hashes.items():
            if k.startswith("route/final/"):
                need(final[k[6:]] == v, "Different final file " + k)
        for suffix in ("spef", "sdf"):
            paths = {k for k in final if k.startswith("final/"+suffix+"/")}
            need(paths and all("route/"+k in hashes for k in paths), "Missing timing view " + suffix)
        return dict(initial=data["metrics"]["initial"], src=data["src"], views=data["verified_sha256"],
                    clock_rule=data["clock_rule"],
                    setup_ns=data["min_setup_ns"], hold_ns=data["min_hold_ns"],
                    status=data["margin"], files=len(hashes))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    how = parser.add_mutually_exclusive_group(required=True)
    how.add_argument("--work", type=Path)
    how.add_argument("--sha256")
    args = parser.parse_args()
    value = args.sha256
    if args.work:
        manifest = archive(args.zip, gather(args.work.resolve()))
        value = digest(args.zip)
    table = read(args.zip, value)
    if args.work:
        need(table == manifest, "Readback differs from source")
    print(json.dumps(dict(zip_sha256=value, **verify_layout(args.zip, table)), indent=2))
