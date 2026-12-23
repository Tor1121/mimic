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
    for name in ("identity.json", "stage.txt", "source.sha256", "before-clock.json", "config_merged.json",
                 "image.txt", "selection.txt", "pdk.txt", "toolchain.json", "kit.json", "flow-inputs.json",
                 "start", "end", "exit.code", "collection.json", "final-hashes.json", "timed-hashes.json",
                 "verified.json", "measure.json", "repair.json", "corners.json", "grid.json", "grid.log",
                 "power.json", "completion.json", "overlaps.log", "e2.json", "precheck/results.xml",
                 "precheck/names.json", "precheck/precheck.log", "precheck/submission.sha256",
                 "physical/latches.log", "physical/boxes.log", "physical/rules.json", "physical/drc.magic.rpt",
                 "physical/magic-drc.log", "physical/map.log", "physical/supply.log", "physical/feedback.txt"):
        add("evidence/" + name, meta / name)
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


def verify_layout(path, hashes):
    """Reopen the actual archive, including the files that went through precheck."""
    with ZipFile(path) as z:
        data = json.loads(z.read("evidence/e2.json"))
        final = json.loads(z.read("evidence/final-hashes.json"))
        inputs = json.loads(z.read("evidence/verified.json"))
        need(all(data[k] == v for k, v in inputs.items()), "Different verified views")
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
        return dict(initial=data["metrics"]["initial"], src=data["src"], views=data["verified_sha256"],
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
