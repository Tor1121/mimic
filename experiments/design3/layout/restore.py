# SPDX-License-Identifier: Apache-2.0
"""Rejoin archived views only after matching a fresh build of the inputs.

Use build.sh with PREPARE_ONLY=1 in a new directory. Unpack the report,
physical, optional database and optional timing-path archives separately.
Guided routes also need the original repair input in the capture archive.
Use --diagnostic to open step reports from a stopped run without certifying.
Inputs include the original final-view digests and every saved step state.
No post-layout check is inferred from the project name or the density.
"""
import argparse
from hashlib import file_digest
import json
import math
from pathlib import Path
import re
import shutil
import sys
import subprocess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"design2"))
from metrics import measurements  # noqa: E402
import corners  # noqa: E402
import dev4  # noqa: E402

IMAGE = "sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190"
LEGACY = "3.1.0rc1"
CURRENT = dev4.VERSION
PHYSICAL = ("def", "nl", "lef", "gds")
DATABASE = ("odb", "sdc", "pnl", "json_h", "vh")


def load(path):
    return json.loads(path.read_bytes())


def digest(p):
    with p.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def require(predicate, failure):
    if not predicate:
        raise ValueError(failure)


def toolchain(record):
    """Classify old receipts without altering them. Bind dev4 to its complete profile."""
    if "toolchain" in record:
        profile = record["toolchain"]
        require(profile == dev4.identify() and profile["version"] == CURRENT,
                "Unknown layout toolchain")
        version = CURRENT
    else:
        version = LEGACY
    require(record.get("toolchain_version", version) == version, "Conflicting layout version")
    require(record.get("historical", version == LEGACY) is (version == LEGACY),
            "Wrong historical layout label")
    return version


def profile(fresh, old):
    """A fresh dev4 preparation and its reports must independently identify the same image."""
    image = (old/"image.txt").read_text().strip()
    new, saved = fresh/"toolchain.json", old/"toolchain.json"
    if new.exists() or saved.exists():
        require(new.is_file() and saved.is_file(), "Missing layout toolchain")
        data = load(saved)
        require(data == load(new) and toolchain({"toolchain": data}) == CURRENT,
                "Different layout toolchain")
        require(image == data["image"], "Different layout image")
        require((fresh/"flow-inputs.json").read_bytes() == (old/"flow-inputs.json").read_bytes(),
                "Different flow inputs")
        if dev4.CORNER in load(fresh/"flow-inputs.json"):
            for key in ("corner.json","flow-inputs-before-corner.json"):
                require((fresh/key).read_bytes()==(old/key).read_bytes(),"Different "+key)
            require(load(fresh/"corner.json")==dev4.corner_receipt(),"Unexpected corner patch")
        return data
    require(image == IMAGE, "Different layout image")
    return None


def restore_power(work, old):
    """Retain the dev4 originals and independently check them on the reconstructed run."""
    fresh = work/"evidence"
    names = ["image.txt", "kit.json", "selection.txt", "flow-inputs.json", "power.json",
             "grid.json", "grid.log", "timed-hashes.json"]
    if load(old/"config_merged.json")["ERROR_ON_ILLEGAL_OVERLAPS"] is False:
        names.extend(["collection.json", "overlaps.log", "final-hashes.json"])
    resumed = (old/"selection.json").is_file()
    if resumed:
        names.append("placement/original.json")
    for name in names:
        src, target = old/name, fresh/name
        require(src.is_file(), "Missing dev4 evidence " + name)
        if target.exists():
            require(digest(src) == digest(target), "Conflicting dev4 evidence " + name)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
    shutil.copytree(old/"repeat-grid", fresh/"repeat-grid")
    dev4.verify(work)
    power = load(fresh/"power.json")
    require(power["resumed"] is resumed, "Unexpected dev4 hold pass")
    return power


def one(folder, relative):
    possible = [p for p in folder.rglob(Path(relative).name)
                if p.is_file() and (p == folder/relative or str(p).endswith("/"+str(relative)))]
    if len(possible) != 1:
        raise ValueError(f"Expected one {relative} in {folder}, got {possible}")
    return possible[0]


def inputs(work, reports, *, diagnostic=False):
    """Require a separately recreated index and byte-for-byte matching merged file."""
    fresh = work/"evidence"
    old = one(reports, "stage.txt").parent
    for name in ("source.sha256", "stage.txt", "config_merged.json"):
        require((fresh/name).read_bytes() == (old/name).read_bytes(), f"Reconstruction differs in {name}")
    variant = (fresh/"variant.txt").read_text().strip()
    if (old/"variant.txt").exists():
        require((old/"variant.txt").read_text().strip() == variant, "Different experiment")
    else:
        require(variant == "b1", "Only the first route archive had no variant label")
    profile(fresh, old)
    if not diagnostic:
        require((old/"exit.code").read_text().strip() == "0", "Layout tool did not finish")
    config = load(fresh/"config_merged.json")
    require(config["CLOCK_PERIOD"] == 20.833333, "Wrong clock")
    recorded = set()
    for item in (fresh/"source.sha256").read_text().splitlines():
        expected, name = item.split("  ", 1)
        path = Path(name)
        require(path not in recorded and path.parent == Path("src") and digest(work/"chip"/path) == expected,
                f"Different source file {name}")
        recorded.add(path)
    actual = {p.relative_to(work/"chip") for pattern in ("*.v", "*.vh", "config*.json")
              for p in (work/"chip/src").glob(pattern)}
    require(recorded and recorded == actual, "Missing or extra design files")
    require(load(work/"chip/src/config_merged.json") == config, "Unmatched configuration")
    return old, variant, config


def views(folder, keys, saved, dest, required):
    checked = {}
    state, = dest.glob("*-openroad-stapostpnr/state_out.json")
    timed = load(state)
    for key in keys:
        entries = [(Path(name), h) for name, h in saved.items()
                   if name.startswith("final/"+key+"/")]
        # The powered netlist directory may contain additional variants.
        if key in (*DATABASE, "nl", "def"):
            entries = [(p, h) for p, h in entries if p.name == Path(timed[key]).name]
        if not entries and key not in required:
            continue
        require(len(entries) == 1, f"Need one {key} in the final state")
        path, h = entries[0]
        require(path.parent == Path("final")/key, f"Unexpected view path {path}")
        options = [p for p in folder.rglob(path.name) if p.is_file() and p.parent.name == key]
        if not options and key not in required:
            # The earliest archives do not carry all the database views.
            continue
        src = one(folder, path.relative_to("final"))
        require(digest(src) == h, f"Different final view {path}")
        target = dest/path
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src, target)
        checked[key] = h
    return checked


def track(run, hashes, selection=None, *, version=LEGACY):
    """Trace the same view path from STA through IR to the final flow state.

    The SHA comes from the original runner's manifest, before moving
    anything. A digest of an unchecked restored file would be circular.
    """
    sta, = run.glob("*-openroad-stapostpnr")
    stop = int(sta.name.split("-")[0])
    states = sorted((int(p.parent.name.split("-")[0]), p) for p in run.glob("[0-9]*-*/state_out.json"))
    steps = [p for n, p in states if n >= stop]
    require(len(steps) > 1 and steps[0] == sta/"state_out.json", "Need all post-STA states")
    sta_state = load(steps[0])
    expected = {LEGACY: "mimic-openroad-irdropreport", CURRENT: "openroad-irdropreport"}[version]
    ir, = run.glob("*-openroad-irdropreport/state_in.json")
    require(re.fullmatch(r"[0-9]+-"+expected, ir.parent.name), "Unexpected IR step for layout version")
    require(sta_state == load(ir), "IR inputs differ from timing")
    entries = []
    timed = set(hashes) & set((*DATABASE, "nl", "def"))
    for k in sorted(timed):
        name = sta_state[k]
        suffix = "/runs/wokwi/"
        if name.count(suffix) == 1:
            rel = Path(name.split(suffix)[-1])
        else:
            require(selection and Path(name).is_absolute() and ".." not in Path(name).parts
                    and not any(ch.isspace() for ch in name) and name.endswith(f"/inputs/{k}/"+Path(name).name)
                    and selection["inputs_sha256"][k] == hashes[k],
                    f"Unrecognised timing path for {k}")
            rel = Path("inputs", k, Path(name).name)
        require(not rel.is_absolute() and ".." not in rel.parts, f"Unsafe path for {k}")
        require((run/"final"/k/rel.name).is_file(), f"Unmatched {k} name")
        for file in steps:
            require(load(file)[k] == name, f"View {k} changed at {file.parent.name}")
        # The original grid reader indexes an unchanged resumed SDC by
        # the full source name following the virtual runs/wokwi/ prefix.
        # It consumes this string as a dictionary key. Never open that path.
        key = name.split(suffix)[-1]
        entries.append(f"{hashes[k]}  runs/wokwi/{key}")
    return "\n".join(entries)+"\n"


def guide_plan(work, folder, checks, capture):
    """Bind both original receipts to the repair input and the two inventories."""
    audits = list(folder.glob("*-project-repairrouting/guides/guide-audit.json"))
    if not (audits or "guides" in checks or capture is not None or
            any((folder/name).exists() for name in ("guide-overlay", "guide-result.json", "inspection"))):
        return None
    require(type(checks.get("guides")) is int and checks["guides"] == 0 and len(audits) == 1,
            "Missing or failed guide collection")
    require(capture is not None, "Missing repair input archive (--capture)")
    inspection = folder/"inspection"
    check = [sys.executable, "-B", HERE/"guides/verify.py", work/"chip/verif/layout/obstacle.py",
             folder/"guide-overlay", audits[0], folder/"repair.json",
             "--capture", one(capture, "before.odb"), "--inspection", inspection/"audit.json"]
    result = subprocess.run(check, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    require(result.returncode == 0, f"Guide inspection failed: {result.stderr.strip()}")
    receipt = json.loads(result.stdout)
    require(receipt["checked_capture"] is True, "Unchecked repair input")
    for saved, checked in ((folder/"guide-result.json", False), (inspection/"verified.json", True)):
        # The first collection precedes reinspection and cannot attest to the copy.
        expected = dict(receipt, checked_capture=checked)
        require(json.dumps(load(saved), sort_keys=True) == json.dumps(expected, sort_keys=True),
                f"Different guide receipt {saved}")
    return receipt


def verify_corners(run, details, nl_hash):
    """Check each value even for archives predating the detailed text reports."""
    sta, = run.glob("*-openroad-stapostpnr")
    state = sta/"state_out.json"
    require(details["sta_sha256"] == digest(state) and details["nl_sha256"] == nl_hash,
            "Unmatched corner summary")
    timed = load(state)["metrics"]
    final = load(run/"final/metrics.json")
    fields = dict(corners.COUNTERS, setup_ns="timing__setup__ws", hold_ns="timing__hold__ws")
    # The original counter includes ena as well as unused clock tree outputs.
    outputs = details.get("unused_clock_outputs")
    require(type(outputs) is int and outputs >= 0, "Corner metric missing unused clock outputs")
    for corner in corners.CORNERS:
        row = details.get(corner)
        require(isinstance(row, dict) and row.keys() == fields.keys(), f"Corner metric list at {corner}")
        values = {field: row[key] for key, field in fields.items()}
        values["timing__unannotated_net__count"] = outputs+1
        for field, summary in values.items():
            key = field+"__corner:"+corner
            observed = (summary, timed.get(key), final.get(key))
            if field in ("timing__setup__ws", "timing__hold__ws"):
                valid = all(type(n) in (float, int) and math.isfinite(n) for n in observed)
            else:
                valid = all(type(n) is int and n >= 0 for n in observed)
            require(valid and summary == observed[1] == observed[2], f"Corner metric mismatch for {key}")
    names = ("ws.min.rpt", "ws.max.rpt", "filter_unannotated.log")
    files = [sta/c/name for c in corners.CORNERS for name in names]
    if any(p.exists() for p in files):
        require(all(p.is_file() for p in files), "Incomplete corner reports")
        require(corners.extract(run) == details, "Corner reports differ")


def restore(work, reports, physical=None, database=None, paths=None, capture=None, *, diagnostic=False):
    require(diagnostic or physical is not None, "Need the physical archive")
    folder, variant, config = inputs(work, reports, diagnostic=diagnostic)
    metadata = {}
    if (folder/"toolchain.json").is_file():
        metadata["toolchain"] = load(folder/"toolchain.json")
    version = toolchain(metadata)
    run = work/"chip/runs/wokwi"
    run.mkdir(parents=True, exist_ok=False)
    for name in ("resolved.json", "error.log", "warning.log"):
        if (folder/name).is_file():
            shutil.copyfile(folder/name, run/name)
    for step in folder.iterdir():
        if step.is_dir() and (step.name == "final" or re.fullmatch(r"[0-9]+-[\w-]+", step.name)):
            shutil.copytree(step, run/step.name)
    if diagnostic:
        # A failed flow can lack final views, timestamps and even a collection.
        # Keep its available step states and logs. Never issue a verification.
        info = dict(**metadata, variant=variant, diagnostic_only=True, reports=str(folder),
                    capture=str(capture) if capture else None)
        if (folder/"exit.code").is_file():
            info["exit_code"] = (folder/"exit.code").read_text().strip()
        (work/"evidence/diagnostic.json").write_text(json.dumps(info, indent=2)+"\n")
        return info
    if version == CURRENT:
        require((folder/"timed-hashes.json").is_file(), "Missing dev4 timing manifest")
        sta, = run.glob("*-openroad-stapostpnr")
        require(all((sta/c/name).is_file() for c in corners.CORNERS
                    for name in ("ws.min.rpt", "ws.max.rpt", "filter_unannotated.log")),
                "Missing dev4 corner reports")
    if paths:
        sta, = run.glob("*-openroad-stapostpnr")
        for name in ("min.rpt", "max.rpt"):
            for corner in ("nom_fast_1p32V_m40C", "nom_slow_1p08V_125C", "nom_typ_1p20V_25C"):
                path = one(paths, corner+"/"+name)
                (sta/corner).mkdir(exist_ok=True)
                shutil.copyfile(path, sta/corner/name)
    saved = load(folder/"final-hashes.json")
    final_metrics = run/"final/metrics.json"
    require(final_metrics.is_file() and saved.get("final/metrics.json") == digest(final_metrics),
            "Final metrics differ from original manifest")
    verified = views(physical, PHYSICAL, saved, run, PHYSICAL)
    if database:
        verified.update(views(database, DATABASE, saved, run, ("odb", "sdc")))
    if version == CURRENT:
        metadata["power"] = restore_power(work, folder)
    if (folder/"timed-hashes.json").exists():
        original = load(folder/"timed-hashes.json")
        for key in verified.keys() & set((*DATABASE, "nl", "def")):
            require(verified[key] == original[key], f"Untimed final {key}")
    delayed = (folder/"selection.json").exists()
    sums = track(run, verified, load(folder/"selection.json") if delayed else None, version=version)
    # The grid and corner readers consult runs/. The original delay
    # selection script looks in the base design directory.
    for base in (run.parent, run.parent.parent):
        (base/"raw-checksums").write_text(sums)
    m = measurements(run, placement_run=folder/"placement" if delayed else None)
    require(m == load(folder/"measure.json"), "Fresh timing, layout or power summary differs")
    require(m["request"] == config["PL_TARGET_DENSITY_PCT"], "Different density request")
    require(m["nl_sha256"] == verified["nl"] and m["def_sha256"] == verified["def"],
            "Timed netlist or layout differs from final archive")
    details = load(folder/"corners.json")
    verify_corners(run, details, verified["nl"])
    info = dict(**metadata, variant=variant, requested=m["request"], initial=m["initial"],
                clock_ns=config["CLOCK_PERIOD"], librelane_status=int((folder/"exit.code").read_text()),
                staged_tree=(folder/"stage.txt").read_text().splitlines()[-2].split()[-1],
                source=(folder/"stage.txt").read_text().splitlines()[-1].split()[-1],
                verified_sha256=verified, reported_checks=load(folder/"collection.json"),
                timing=m, corners=details)
    if version == CURRENT:
        require(info["reported_checks"].get("power") == 0, "Missing or failed power verification")
    receipt = guide_plan(work, folder, info["reported_checks"], capture)
    if receipt:
        info["guide_plan"] = receipt
    if delayed:
        info.update(selection=load(folder/"selection.json"), compare=load(folder/"compare.json"),
                    ordinary=load(folder/"placement/original.json"))
        require(info["selection"]["src"] == info["source"], "Different delay selection source")
        base = info["ordinary"]
        require(toolchain(base) == version, "Different original layout toolchain")
        if "guides" in base["reported_checks"] or "guide_plan" in base:
            require(base["reported_checks"].get("guides") == 0 and
                    base.get("guide_plan", {}).get("checked_capture") is True,
                    "Unchecked guide inspection on the original route")
    (work/"evidence/verified.json").write_text(json.dumps(info, indent=2)+"\n")
    return info


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("work", "reports"):
        p.add_argument(name, type=Path)
    p.add_argument("physical", type=Path, nargs="?")
    p.add_argument("--database", type=Path)
    p.add_argument("--paths", type=Path)
    p.add_argument("--capture", type=Path, help="Unpacked archive containing before.odb")
    p.add_argument("--diagnostic", action="store_true", help="Restore step reports only, no verified.json")
    args = p.parse_args()
    paths = {k: v.resolve() if isinstance(v, Path) else v for k, v in vars(args).items()}
    print(json.dumps(restore(**paths), indent=2))
