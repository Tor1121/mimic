"""Start a separate layout run from the selected chip's own extracted route."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

if __package__:
    from .choose import plan, read
else:
    from choose import plan, read

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MAIN = "9c0d8b7eda14f6f720f01067e29c2f855fd0c61e"
SRC = "63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb"
INPUTS = ("odb", "def", "sdc", "nl", "pnl", "json_h", "vh")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def dump(path, values):
    path.write_text(json.dumps(values, indent=2) + "\n")


def overlay(config):
    """Put the new configuration next to src and keep every design setting."""
    result = json.loads(json.dumps(config))
    steps = result["meta"]["substituting_steps"]
    before = "-OpenROAD.DetailedRouting"
    if steps[before] != "Project.RepairRouting":
        raise ValueError("Use a completed build with the normal repair")
    steps[before] = "Project.RestoreObstructions"
    steps["+Project.RestoreObstructions"] = "Project.HoldReserve"
    for key in ("PDN_CFG", "VERILOG_FILES", "FP_DEF_TEMPLATE"):
        result[key] = json.loads(json.dumps(result[key]).replace("dir::", "dir::src/"))
    return result


def copy_input(run, key, old, work):
    """The final view must be exactly the one that supplied timing."""
    file = run / "final" / key / old.name
    target = work / "inputs" / key / old.name
    target.parent.mkdir(parents=True, exist_ok=True)
    if file.is_file():
        shutil.copyfile(file, target)
    else:
        with gzip.open(str(file) + ".gz", "rb") as a, target.open("xb") as b:
            shutil.copyfileobj(a, b)
    return target


def design(combined):
    if not combined:
        return MAIN, SRC
    record = json.loads((HERE.parent / "combined/near-pins.json").read_bytes())
    return record["staged_tree"], record["source"]


def prepare(base, work, threshold, reset_threshold=None, *, combined=False):
    revision, source = design(combined)
    run = base / "runs/wokwi"
    sta, = run.glob("*-openroad-stapostpnr")
    config = json.loads(read(base / "src/config_merged.json"))
    resolved = json.loads(read(run / "resolved.json"))
    if config["PL_TARGET_DENSITY_PCT"] not in (40, 47, 48):
        raise ValueError("Unknown density")
    for ident in ("PL_TARGET_DENSITY_PCT", "CLOCK_PERIOD", "DESIGN_NAME",
                  "PL_RESIZER_HOLD_SLACK_MARGIN", "GRT_RESIZER_HOLD_SLACK_MARGIN"):
        if config[ident] != resolved[ident]:
            raise ValueError(f"Setting changed at {ident}")
    if config["CLOCK_PERIOD"] != 20.833333:
        raise ValueError("Expected the 48 MHz design")
    if base == work or (work / "reserve-pins.txt").exists():
        raise ValueError("Use a separate, fresh directory for the second route")
    # Compare the actual files, including the scripts outside src.
    names = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", revision, "--", "src", "verif/layout",
         "librelane_plugin_mimic.py", "librelane_plugin_route.py", "librelane_plugin_sram_pdn.py",
         "odb_stripes.py", "flow/trim_macro_lef.py", "info.yaml"], cwd=ROOT, text=True).splitlines()
    if not names or subprocess.check_output(
            ["git", "rev-parse", f"{revision}:src"], cwd=ROOT, text=True).strip() != source:
        raise ValueError("Unexpected hardware revision")
    for name in names:
        expected = subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=ROOT)
        if (base / name).read_bytes() != expected or (work / name).read_bytes() != expected:
            raise ValueError(f"Different source file {name}")
    pins, record = plan(sta, threshold, reset_threshold, paired=combined)
    state = json.loads(read(sta / "state_out.json"))
    initial = {"metrics": state["metrics"]}
    # An archived run may have moved or compressed its intermediate views.
    # Use its original checksums when those files are no longer available.
    hashes = {}
    if (base / "raw-checksums").exists():
        for line in (base / "raw-checksums").read_text().splitlines():
            digest, name = line.split("  ", 1)
            hashes[name] = digest
    inputs = {}
    for key in INPUTS:
        old = Path(state[key])
        new = copy_input(run, key, old, work)
        digest = sha(new)
        relative = "runs/wokwi/" + str(old).split("/runs/wokwi/")[-1]
        original = run / relative.removeprefix("runs/wokwi/")
        expected = hashes.get(relative)
        if expected is None:
            # When placement was resumed, unchanged headers may still
            # refer to the checked input instead of a generated file.
            expected = sha(original if "/runs/wokwi/" in str(old) else old)
        if expected != digest:
            raise ValueError(f"Different {key} file in the timing step")
        initial[key] = str(new)
        inputs[key] = digest
    record.update(base=revision, src=source, request=config["PL_TARGET_DENSITY_PCT"], inputs_sha256=inputs)
    for name in ("librelane_plugin_reserve.py", "reserve.tcl"):
        shutil.copyfile(HERE / name, work / name)
    with (work / "reserve-pins.txt").open("x") as f:
        for pin in sorted(pins):
            print(pin, pins[pin], file=f)
    record["selection_sha256"] = sha(work / "reserve-pins.txt")
    dump(work / "initial.json", initial)
    dump(work / "reserve.json", overlay(config))
    dump(work / "selection.json", record)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="original build with runs/wokwi")
    parser.add_argument("work", type=Path, help="fresh copy of the same sources and tt directory")
    parser.add_argument("--threshold", type=float, default=0.330, help="select paths below this many ns")
    parser.add_argument("--reset-threshold", type=float, help="allow more margin on reset branches, in ns")
    parser.add_argument("--combined", action="store_true", help="two-feature source and narrow data-pin window")
    args = parser.parse_args()
    print(json.dumps(prepare(args.base.resolve(), args.work.resolve(), args.threshold, args.reset_threshold,
                             combined=args.combined), indent=2))
