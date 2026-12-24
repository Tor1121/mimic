# SPDX-License-Identifier: Apache-2.0
"""Read an archived timing job offline and connect the selected delay file to its route."""
from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path, PurePosixPath
import re


TOP = "tt_um_tor1121_mimic"
SPEF = TOP + ".nom.spef"
SLOW, TYP, FAST = CORNERS = ("nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C")
PARAMETERS = {"slow": (SLOW, "1.080", "125.000"), "fast": (FAST, "1.320", "-40.000")}
SUFFIX = dict(nl="nl.v", pnl="pnl.v", json_h="h.json")
REPEATED = ("repeat.log", "repeat-state_in.json", "repeat-state_out.json", "corner.sdf.gz")
LAB = Path(__file__).resolve().parents[1]
LEGACY = "3.1.0rc1"
DEV4 = {
    "version": "3.1.0.dev4",
    "image": "sha256:0ee0c29375b52a4b4e5b567d18ce37f4e6d85207f5b27e6990fed347cd3e9b15",
    "manifest": "sha256:af2405f5d48d8fe14d406ecce913811177a95e365e3b625859677307cace2469",
    "pdk": "89d42ee6d2fd9b50b86a1aada6fee6673c3e6008",
    "lef_sha256": "a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a",
}
MODELS = {
    "sg13cmos5l_udp.v": "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055",
    "sg13cmos5l_stdcell.v": "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735",
    "RM_IHPSG13_1P_core_behavioral_bm_bist.v":
        "d0a6258f8e9c93d1d5b1f78c0a1d66f30d28b1ad8037e5e07f53d1a4e3670b12",
    "RM_IHPSG13_1P_1024x16_c2_bm_bist.v":
        "c02a559c25515dc90f7a2266ef4b1eb2dc50d8a779f1853b2ca698fe980acc11",
}
STATE = {"c2": 5724, "d2": 5726, "e1": 5742}
REFERENCE = "773f7fb7de14f41ede6586c1e976e08766734a80"
COMMANDS = "a37ea9fe262b9fa8312361808808a18f9f77c35eb08ce3b210ccd195fb2c134a"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(v):
    return type(v) in (float, int) and isfinite(v)


def digest(v):
    return isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)


def zero(d, key):
    require(number(d.get(key)) and d[key] == 0, f"Missing or nonzero {key}")


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs), "Repeated JSON field")
    return d


def relative(view):
    return f"final/{view}/{TOP}.{SUFFIX.get(view, view)}"


def profile(ref, require_dev4):
    """Validate the restored route's identity before accepting either corner."""
    variant = ref["variant"]
    require(variant in STATE, "Unknown circuit")
    current = "toolchain" in ref
    version = DEV4["version"] if current else LEGACY
    require(ref.get("toolchain_version", version) == version
            and ref.get("historical", not current) is (not current), "Conflicting toolchain label")
    if not current:
        require(not require_dev4 and variant != "e1" and "power" not in ref
                and "power" not in ref.get("reported_checks", {}), "Missing dev4 toolchain")
        return version
    require(ref["toolchain"] == DEV4, "Wrong dev4 toolchain")
    identity = json.loads((LAB / "identity.json").read_bytes(), object_pairs_hook=unique)
    expected = identity["variants"][variant]
    require(ref["source"] == expected["src"] and ref.get("staged_tree") == expected["tree"],
            "Wrong staged source or tree")
    power = ref.get("power", {})
    require(power.get("toolchain") == DEV4, "Power and route toolchains differ")
    zero(ref.get("reported_checks", {}), "power")
    require(power.get("step_sha256", {}).get("openroad-stapostpnr") == ref["corners"]["sta_sha256"],
            "Power and route STA states differ")
    for view in ("odb", "sdc"):
        require(power.get("grid", {}).get(view + "_sha256") == ref["verified_sha256"][view],
                "Grid and timing inputs differ for " + view)
    require(power.get("resumed") is ("ordinary" in ref), "Missing or unexpected original route")
    return version


def check_reference(ref, report, manifest):
    views = ref["verified_sha256"]
    require(ref["variant"] in STATE and re.fullmatch("[0-9a-f]{40}", ref["source"])
            and number(ref["initial"]) and 0 < ref["initial"] < 100
            and ref["clock_ns"] == 20.833333, "Wrong circuit, density or clock")
    require(all(ref[k] == report[k] for k in ("variant", "source", "initial"))
            and views == report["views"], "Route or input views disagree")
    require({"nl", "def", "odb", "sdc", "lef", "gds"} <= views.keys()
            <= {"nl", "def", "odb", "sdc", "lef", "gds", "pnl", "json_h", "vh"}
            and all(map(digest, views.values())) and digest(report["spef"]), "Incomplete inputs")
    require(ref["corners"]["nl_sha256"] == views["nl"] and digest(ref["corners"]["sta_sha256"]),
            "Original timing identity")
    expected = {relative(view): value for view, value in views.items()}
    expected["final/spef/nom/" + SPEF] = report["spef"]
    require(report["corners"].keys() == set(CORNERS), "Wrong timing corner set")
    for name, row in report["corners"].items():
        old = ref["corners"][name]
        for key in ("setup", "hold", "slew", "cap", "fanout", "unexplained"):
            zero(old, key)
        for key in ("setup_ns", "hold_ns"):
            require(number(row[key]) and number(old[key]) and row[key] == old[key] > 0,
                    f"Changed original {name} {key}")
        require(digest(row["original"]) and digest(row["sdf"])
                and row["same_file"] is (row["sdf"] == row["original"]), f"Bad SDF record {name}")
        expected[f"final/sdf/{name}/{TOP}__{name}.sdf"] = row["original"]
    for key in ("sdf", "original"):
        require(len({r[key] for r in report["corners"].values()}) == 3, f"Shared {key} file")
    if manifest is not None:
        for label, value in expected.items():
            require(manifest.get(label) == value, "Original digest mismatch " + label)


def check_repeat(before, after, log, report):
    # Treat paths written by another machine purely as labels. Never open them.
    root = PurePosixPath(before["nl"])
    require(root.is_absolute() and ".." not in root.parts and len(root.parents) > 4,
            "Malformed archived netlist path")
    chip = root.parents[4]
    require(chip.name == "chip", "Unexpected archived root")
    views = {v: str(chip / "runs/wokwi" / relative(v))
             for v in report["views"] if v not in ("gds", "lef")}
    folder = PurePosixPath(before["spef"]["nom_*"]).parent.name
    require(re.fullmatch(r"[A-Za-z0-9_-]+-in", folder), "Unexpected extraction folder")
    views["spef"] = {"nom_*": str(chip / folder / SPEF)}
    require(before == dict(views, metrics={}), "Stale or changed initial state")
    step = chip / "runs" / folder[:-3] / "01-openroad-stapostpnr"
    for kind in ("lib", "sdf"):
        views[kind] = {name: str(step / name / f"{TOP}__{name}.{kind}") for name in CORNERS}
    metrics = after["metrics"]
    require(after == dict(views, metrics=metrics), "Changed input or wrong generated output path")
    require("OpenROAD.STAPostPNR" in log and all(k in log for k in CORNERS)
            and "Flow complete." in log, "Incomplete timing log")
    # The exact six slacks come from the raw state, not the summary or rounded r2r values.
    limits = ["design__max_" + k + "_violation__count" for k in ("slew", "cap", "fanout")]
    limits.append("timing__unannotated_net_filtered__count")
    for arc in ("setup", "hold"):
        limits.extend("timing__" + arc + k for k in
                      ("__wns", "__tns", "_vio__count", "_r2r_vio__count"))
        key = "timing__" + arc + "__ws"
        slacks = []
        for corner, row in report["corners"].items():
            value = metrics[key + "__corner:" + corner]
            require(number(value) and value == row[arc + "_ns"], "Changed " + key + " " + corner)
            slacks.append(value)
        require(number(metrics[key]) and metrics[key] == min(slacks), "Changed worst " + key)
    for limit in limits:
        zero(metrics, limit)
        for name in CORNERS:
            zero(metrics, limit + "__corner:" + name)


def check_delay(path, corner, expected):
    # Consume through the gzip trailer. Bind the decompressed bytes, independent of packing.
    _, volts, temp = PARAMETERS[corner]
    h = sha256()
    with (gzip.open(path, "rb") if path.suffix == ".gz" else path.open("rb")) as f:
        header = []
        for _ in range(12):
            line = f.readline(4096)
            h.update(line)
            header.append(line.decode("ascii").strip())
        require(header[0] == "(DELAYFILE" and {f'(DESIGN "{TOP}")', "(DIVIDER .)",
                "(TIMESCALE 1ns)", f"(VOLTAGE {volts}::{volts})",
                f"(TEMPERATURE {temp}::{temp})"} <= set(header), "Wrong delay corner or design")
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    require(h.hexdigest() == expected, "Wrong delay digest")


def check(directory, corner, manifest=None, sdf=None, timing_only=False, require_dev4=False):
    evidence = {}

    def read(path):
        data = path.read_bytes()
        evidence[path.name] = sha256(data).hexdigest()
        if path.suffix == ".log":
            return data.decode("utf8")
        return json.loads(data, object_pairs_hook=unique)

    ref, report = (read(directory / k) for k in ("verified.json", "timing.json"))
    check_reference(ref, report, read(manifest) if manifest is not None else None)
    version = profile(ref, require_dev4)
    current = version == DEV4["version"]
    if "ordinary" in ref:
        base = ref["ordinary"]
        require("ordinary" not in base and profile(base, current) == version
                and all(base[k] == ref[k] for k in ("variant", "source", "staged_tree")),
                "Mismatched original route")
    name = PARAMETERS[corner][0]
    row = report["corners"][name]
    repeated = any(not r["same_file"] for r in report["corners"].values())
    if repeated or any((directory / k).exists() for k in REPEATED):
        repeated = True
        for k in REPEATED:
            require((directory / k).is_file(), "Missing " + k)
        check_repeat(read(directory / REPEATED[1]), read(directory / REPEATED[2]),
                     read(directory / REPEATED[0]), report)
        check_delay(directory / "corner.sdf.gz", corner, row["sdf"])
    else:
        require(sdf is not None, "Supply the original delay file with --sdf")
    if sdf is not None:
        check_delay(sdf, corner, row["sdf"])
    if not timing_only:
        result = read(directory / "result.json")
        require(result["variant"] == ref["variant"] and result["corner"] == result["timing"]["corner"]
                == corner and result["sdf_sha256"] == row["sdf"]
                and result["nl_sha256"] == report["views"]["nl"], "Wrong simulator inputs")
        if current:
            require(result.get("models") == MODELS, "Different dev4 simulation models")
            require(result.get("state") == STATE[ref["variant"]] and result.get("latches") == 2963,
                    "Different state inventory")
            require(result.get("reference") == REFERENCE and result.get("commands_sha256") == COMMANDS,
                    "Different saved workload")
    return dict(variant=ref["variant"], initial=ref["initial"], source=ref["source"], corner=corner,
                toolchain_version=version, historical=not current,
                models_checked=current and not timing_only,
                repeated=repeated, manifest_checked=manifest is not None, simulator_bound=not timing_only,
                same_file=row["same_file"], nl_sha256=report["views"]["nl"], sdf_sha256=row["sdf"],
                spef_sha256=report["spef"], evidence_sha256=evidence,
                slacks_ns={k: [v["setup_ns"], v["hold_ns"]] for k, v in report["corners"].items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("corner", choices=PARAMETERS)
    parser.add_argument("--manifest", type=Path, help="Original route final-hashes.json")
    parser.add_argument("--sdf", type=Path, help="External raw delay file, required for an original job")
    parser.add_argument("--timing-only", action="store_true", help="Skip the simulator result")
    parser.add_argument("--require-dev4", action="store_true", help="Reject historical timing archives")
    print(json.dumps(check(**vars(parser.parse_args())), sort_keys=True, allow_nan=False))
