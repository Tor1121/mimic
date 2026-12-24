# SPDX-License-Identifier: Apache-2.0
"""Save independent evidence on success, a stopped repair or a partial run."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

PRIOR = Path(__file__).resolve().parents[2] / "design2"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def collect(folder):
    out = folder / "evidence"
    chip = folder / "chip"
    run = chip / "runs" / "wokwi"
    out.mkdir(exist_ok=True)
    # Preserve both clean and failed runs, including the exact diagnostics of
    # steps which do not reach state_out. Keep a fresh grid run separate.
    grid = chip / "runs/grid"
    if grid.is_dir():
        for pat in ("resolved.json", "error.log", "warning.log", "*-mimic-checkpowergrid/*.log",
                    "*-mimic-checkpowergrid/*.rpt", "*-mimic-checkpowergrid/state_*.json"):
            for p in grid.glob(pat):
                target = out / "repeat-grid" / p.relative_to(grid)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, target)
    states = {}
    audit = (out/"guide-overlay").exists()
    failed = not (out/"exit.code").is_file() or (out/"exit.code").read_text().strip() != "0"
    for path in sorted(run.glob("*-project-repairrouting/state_*.json")):
        state = json.loads(path.read_text())
        states[path.stem] = {key: digest(Path(state[key])) for key in ("odb", "def", "nl", "pnl", "sdc")
                             if key in state and Path(state[key]).is_file()}
        if path.stem == "state_in" and "odb" in states[path.stem] and (audit or failed):
            original = Path(state["odb"]).resolve(strict=True)
            if not original.is_relative_to(run) or original.suffix != ".odb":
                raise ValueError("Unexpected source for repair input")
            checkpoint = folder/"capture"
            checkpoint.mkdir()
            odb = checkpoint/"before.odb"
            shutil.copyfile(original, odb)
            if digest(odb) != states[path.stem]["odb"]:
                raise ValueError("Database changed during capture")
    (out / "repair.json").write_text(json.dumps(states, indent=2) + "\n")
    # CTS is the first step that sees the selected clock rule. Preserve the
    # exact placement and GRT inputs even when a later step times out.
    inputs = {}
    for name in ("cts", "globalrouting"):
        for source in run.glob(f"*-openroad-{name}/state_in.json"):
            state = json.loads(source.read_bytes())
            inputs[name] = {key: digest(Path(state[key])) for key in ("odb", "sdc", "nl")
                            if state.get(key) and Path(state[key]).is_file()}
    (out / "router-inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")
    for pattern in ("resolved.json", "error.log", "warning.log", "final/metrics.*", "*/runtime.txt",
                    "*/state_out.json", "*/state_in.json", "*/trial-metrics.json", "*/*repair*.log",
                    "*-project-repairrouting/apply/*.log", "*-project-repairrouting/repairs.json",
                    "*-project-repairrouting/probe-drt.json", "*-openroad-detailedrouting/config.json",
                    "*-project-repairrouting/guides/*.log",
                    "*-project-repairrouting/guides/guide-audit.json",
                    "*-openroad-globalplacement/openroad-globalplacement.log",
                    "*-mimic-seedgroups/*.log", "*-mimic-seedgroups/positions.json",
                    "*-openroad-cts/config.json", "*-openroad-cts/openroad-cts.log",
                    "*-openroad-globalrouting/config.json", "*-openroad-globalrouting/*.log",
                    "*-openroad-globalrouting/openroad-globalrouting.process_stats.json",
                    "*-openroad-resizertimingpostgrt/*.log",
                    "*-openroad-stapostpnr/*/summary.rpt", "*-openroad-stapostpnr/*/ws.*.rpt",
                    "*-openroad-stapostpnr/*/skew.*.rpt",
                    "*-openroad-stapostpnr/*/filter_unannotated.log", "*-openroad-irdropreport/irdrop.rpt",
                    "*-openroad-irdropreport/*.log", "*-mimic-checkpowergrid/*.rpt",
                    "*-mimic-checkpowergrid/*.log", "*-project-*/*.log",
                    "*-openroad-generatepdn/*-grid-errors.rpt", "*-checker-powergridviolations/*.log",
                    "*-magic-spiceextraction/*.log", "*-netgen-lvs/*.log", "*-netgen-lvs/reports/lvs.netgen.*",
                    "*-magic-drc/magic-drc.log", "*-magic-drc/reports/drc.magic.rpt",
                    "*-magic-spiceextraction/feedback.txt", "*-magic-spiceextraction/cif_scale.txt",
                    "*-project-holdreserve/*.log",
                    "*-netgen-lvs/reports/lvs.rpt", "*-yosys-synthesis/reports/stat.rpt"):
        for path in run.glob(pattern):
            if path.is_file():
                dest = out / path.relative_to(run)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
    if (chip / "flow.log").exists():
        shutil.copyfile(chip / "flow.log", out / "flow.log")
    hashes = {str(p.relative_to(run)): digest(p) for p in sorted((run / "final").rglob("*")) if p.is_file()}
    (out / "final-hashes.json").write_text(json.dumps(hashes, indent=2) + "\n")
    # Keep hashes of the original inputs at the paths in the timing state,
    # before archiving or renaming any files.
    for path in run.glob("*-openroad-stapostpnr/state_out.json"):
        timed = json.loads(path.read_bytes())
        sums = {key: digest(Path(timed[key])) for key in ("def", "nl", "odb", "sdc", "pnl", "vh", "json_h")
                if timed.get(key) and Path(timed[key]).is_file()}
        (out / "timed-hashes.json").write_text(json.dumps(sums, indent=2) + "\n")
    rc = {}
    if audit:
        check = Path(__file__).resolve().parent/"guides/verify.py"
        judgements = list(out.glob("*-project-repairrouting/guides/guide-audit.json"))
        if len(judgements) != 1:
            rc["guides"] = 1
        else:
            args = [sys.executable, "-B", check, chip/"verif/layout/obstacle.py", out/"guide-overlay",
                    judgements[0], out/"repair.json"]
            with (out/"guide-result.json").open("w") as f, (out/"guide-result.err").open("w") as err:
                rc["guides"] = subprocess.run(args, stdout=f, stderr=err).returncode
    for script in ("measure", "corners", "completion", "power"):
        src = (PRIOR / "reserve" if script == "completion" else PRIOR) / (script + ".py")
        if script == "measure":
            src = Path(__file__).with_name("metrics.py")
        if script == "power":
            with (out/"power.log").open("w") as log:
                rc[script] = subprocess.run([sys.executable, "-B", Path(__file__).with_name("power.py"),
                                             folder], stdout=log, stderr=subprocess.STDOUT).returncode
            if rc[script]:
                print((out/"power.log").read_text(), file=sys.stderr)
            continue
        cmd = [sys.executable, "-B", src, run]
        if script == "measure" and (out / "placement").exists():
            cmd += ["--placement-run", out / "placement"]
        with (out / (script + ".json")).open("w") as f, (out / (script + ".err")).open("w") as err:
            rc[script] = subprocess.run(cmd, stdout=f, stderr=err).returncode
    checks = {
        "latches": ("verif/netlist/check_latches.py", *run.glob("final/nl/*.nl.v")),
        "supply": ("verif/layout/macro_supply.py", "check", *run.glob("final/def/*.def")),
        "macro_drc": ("verif/layout/macro_supply.py", "drc", *run.glob("final/def/*.def"),
                      *run.glob("*-magic-drc/reports/drc.magic.rpt")),
        "overlaps": ("verif/layout/macro_supply.py", "overlaps", *run.glob("final/def/*.def"),
                     *run.glob("*-magic-spiceextraction/feedback.txt")),
    }
    for name, args in checks.items():
        maps = [] if name == "latches" else sorted((chip / "verif/layout").glob("*.supply.json"))
        with (out / (name + ".log")).open("w") as f:
            rc[name] = subprocess.run([sys.executable, "-B", *args, *maps], cwd=chip, stdout=f,
                                      stderr=subprocess.STDOUT).returncode
    (out / "collection.json").write_text(json.dumps(rc, indent=2) + "\n")
    print((out / "measure.json").read_text(), rc)
    return int(any(rc.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    sys.exit(collect(args.folder.resolve()))
