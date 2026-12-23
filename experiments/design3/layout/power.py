# SPDX-License-Identifier: Apache-2.0
"""Check the physical steps of the dev4 pilot directly in their own state records."""
import json
from decimal import Decimal
from pathlib import Path
from argparse import ArgumentParser

from dev4 import GRID, HERE, LEF, PDK, VERSION, digest, dump, identify, load, require, validate
from grid import STEP, NETS, check_grid, rail
import macro_feedback

LVS = "design__lvs_error__count"
OVERLAP = macro_feedback.METRIC
COMMON = ("openroad-stapostpnr", "openroad-irdropreport", "magic-spiceextraction",
          "checker-illegaloverlap", "netgen-lvs", "checker-lvs")
FIRST = ("openroad-generatepdn", "project-extendpowerstripes", STEP,
         "checker-powergridviolations", "project-repairrouting")
SECOND = ("project-restoreobstructions", "project-holdreserve")


def step(run, name):
    candidates = list(run.glob("[0-9]*-" + name))
    require(len(candidates) == 1, "Missing or duplicate " + name)
    return candidates[0]


def checked_steps(run, resume):
    ordered = {}
    for name in (*(SECOND if resume else FIRST), *COMMON):
        folder = step(run, name)
        require((folder/"state_in.json").is_file() and (folder/"state_out.json").is_file(),
                f"Incomplete {name}")
        ordered[name] = folder
    numbers = [int(p.name.split("-")[0]) for p in ordered.values()]
    require(numbers == sorted(set(numbers)), "Wrong step order")
    for invalid in ("mimic-sramcheckpowergrid", "mimic-openroad-irdropreport",
                    "mimic-magic-spiceextraction"):
        require(not any(run.glob("*-" + invalid)), "Found check-only SRAM step")
    return ordered


def output(folder):
    return load(folder / "state_out.json")


def zero(metrics, key):
    require(type(metrics[key]) is int and metrics[key] == 0, "Check failed " + key)


def group_placement(trial):
    """Read the custom step, both state transitions and the native placer command."""
    before=step(trial,"odb-applydeftemplate")
    group=step(trial,"mimic-seedgroups")
    place=step(trial,"openroad-globalplacement")
    require(output(before)==load(group/"state_in.json") and
            output(group)==load(place/"state_in.json"),"Broken group placement handover")
    entry=output(before)
    seeded=output(group)
    for item in (entry,seeded):
        zero(item["metrics"],GRID)
    for key in ("nl","sdc","pnl"):
        require(entry[key]==seeded[key],"Changed design or constraints while setting hints")
    require(load(group/"positions.json")==load(HERE/"routing/e1-49-seeds.json"),
            "Different placement hints")
    require("Mimic placed 31552 movable seeds with one fixed SRAM" in
            (group/"mimic-seedgroups.log").read_text(),"Missing placement step")
    log=(place/"openroad-globalplacement.log").read_text()
    cmd,=[s for s in log.splitlines() if s.startswith("+ global_placement ")]
    require(all(flag in cmd.split() for flag in
                ("-timing_driven","-routability_driven","-skip_initial_place"))
            and "Odb location = 31552" in log and "[InitialPlace]" not in log,
            "Native placer ignored the starting positions")
    return {group.name:digest(group/"state_out.json"),"seed_positions":digest(group/"positions.json")}


def review(work, paths, final):
    """Bind native Magic feedback to the unique timed DEF of this placement."""
    trial = work / "chip/runs/wokwi"
    meta = work / "evidence"
    extract = paths["magic-spiceextraction"]
    require(Decimal((extract / "cif_scale.txt").read_text().strip()) == Decimal("0.005"),
            "Unexpected Magic feedback scale")
    timed = output(paths["openroad-stapostpnr"])
    design, = (trial / "final/def").glob("*.def")
    require(load(extract / "state_in.json")["def"] == timed["def"] and
            digest(design) == load(meta / "timed-hashes.json")["def"] ==
            load(meta / "final-hashes.json")[design.relative_to(trial).as_posix()],
            "Extraction, timed and final DEF differ")
    observed = final[OVERLAP]
    for name in ("magic-spiceextraction", "checker-illegaloverlap"):
        value = output(paths[name])["metrics"][OVERLAP]
        require(type(value) is int and value == observed, "Overlap metric changed after " + name)
    return macro_feedback.inspect(work / "chip/verif/layout", design, extract / "feedback.txt", observed)


def check(work, *, classify=False):
    meta = work / "evidence"
    trial = work / "chip/runs/wokwi"
    profile = identify()
    require((meta / "image.txt").read_text().strip() == profile["image"], "Other image")
    require((meta / "selection.txt").read_text().split() == [VERSION, profile["pdk"]],
            "Unexpected PDK selection in LibreLane")
    kit = load(meta / "kit.json")
    assets = {line.split()[1]: line.split()[0] for line in (HERE / "pdk.sha256").read_text().splitlines()}
    require(kit["assets"] == assets and kit["toolchain"] == profile, "Other kit")
    config = load(trial / "resolved.json")
    resumed = "Project.HoldReserve" in config["meta"]["substituting_steps"].values()
    validate(config, resolved=True, resume=resumed, classify=classify)
    require(config["ERROR_ON_LVS_ERROR"] is True and config["PDK_ROOT"] == kit["root"], "LVS or PDK")
    paths = checked_steps(trial, resumed)
    hashes = {}
    for name, folder in paths.items():
        hashes[name] = digest(folder / "state_out.json")
        for path in folder.glob("*.log"):
            require(not any(s in path.read_text(errors="replace") for s in
                            ("mimic_check.lef", "MIMIC_CHECK_LEF", "SRAM check master",
                             "Restored the foundry master")), "LEF substitution in " + name)
    if not resumed:
        stripe = paths["project-extendpowerstripes"]
        grid = paths[STEP]
        require(output(stripe) == load(grid / "state_in.json"), "Grid skipped the stripes")
        check_grid(grid, fresh=False)
        zero(output(paths["checker-powergridviolations"])["metrics"], GRID)
        if config.get("PL_SKIP_INITIAL_PLACEMENT"):
            hashes.update(group_placement(trial))
        repair = paths["project-repairrouting"]
        require(load(repair / "trial-metrics.json") and load(repair / "repairs.json"),
                "Missing repair evidence")
    else:
        parent = load(meta / "placement/original.json")
        require(parent["toolchain"] == profile and parent["reported_checks"]["power"] == 0,
                "Unconfirmed base or mixed repair")

    sta, ir = paths["openroad-stapostpnr"], paths["openroad-irdropreport"]
    require(output(sta) == load(ir / "state_in.json"), "IR input changed")
    ir_report = ir / "irdrop.rpt"
    text = ir_report.read_text()
    for net in NETS:
        rail(text, net)
        require(f"analyze_power_grid -net {net}" in text, "Missing IR job for " + net)
    require(text.count("Worstcase IR drop") == len(NETS), "Missing rail report")
    final = load(trial / "final/metrics.json")
    extract = paths["magic-spiceextraction"]
    lvs = paths["netgen-lvs"]
    require((extract / "feedback.txt").is_file(), "No extraction feedback")
    require(output(extract)["spice"] == load(lvs / "state_in.json")["spice"] and
            bool(output(extract)["spice"]), "LVS input differs from extraction")
    extra = {}
    if classify:
        extra["overlap_review"] = review(work, paths, final)
        antennas = step(trial, "openroad-checkantennas-1")
        for key in ("antenna__violating__nets", "antenna__violating__pins"):
            zero(output(antennas)["metrics"], key)
            zero(final, key)
        hashes["openroad-checkantennas-1"] = digest(antennas / "state_out.json")
    else:
        # Retain the native zero-only reader for records with the old stop enabled.
        for name in ("magic-spiceextraction", "checker-illegaloverlap"):
            zero(output(paths[name])["metrics"], OVERLAP)
        zero(final, OVERLAP)
    for name in ("netgen-lvs", "checker-lvs"):
        zero(output(paths[name])["metrics"], LVS)
    for key in (LVS, GRID):
        zero(final, key)
    netgen = lvs / "reports/lvs.netgen.rpt"
    netgen_json = lvs / "reports/lvs.netgen.json"
    require("Netlists match" in netgen.read_text() and load(netgen_json), "No Netgen match")
    # No prior metrics when checking the final database a second time.
    again = step(meta / "repeat-grid", STEP)
    counts = check_grid(again, fresh=True)
    recorded = load(meta / "grid.json")
    timed = load(meta / "timed-hashes.json")
    for key in ("odb", "sdc"):
        counts[key + "_sha256"] = timed[key]
    require(recorded == counts, "Grid inputs differ from STA")
    require((meta / "grid.log").stat().st_size > 0, "Missing final grid log")
    return dict(**extra, toolchain=profile, raw_lef=str(Path(kit["root"]) / PDK / LEF),
                step_sha256=hashes, grid=counts, ir_sha256=digest(ir_report),
                lvs_sha256=digest(netgen), netgen_json_sha256=digest(netgen_json),
                feedback_sha256=digest(extract / "feedback.txt"), lvs_errors=final[LVS],
                illegal_overlaps=final[OVERLAP], initial_grid=final[GRID], resumed=resumed)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    a = p.parse_args()
    data = check(a.work.resolve(), classify=True)
    dump(a.work / "evidence/power.json", data)
    print(json.dumps(data, sort_keys=True))
