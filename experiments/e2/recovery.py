# SPDX-License-Identifier: Apache-2.0
"""Recheck the 50% guide-step recovery against its pre-failure checkpoint."""
import argparse
import json
from pathlib import Path
import clock_rule
from physical import HERE, digest, load, require, source


def verify(work):
    chip, meta, old = work / "chip", work / "evidence", work / "before-api"
    run = chip / "runs/wokwi"
    step = "47-project-repairrouting"
    target = run / step
    manifest = load(HERE / "evidence/n50-47.json")
    require(manifest["step"] == step, "Wrong checkpoint")
    for path, wanted in manifest["files"].items():
        require(digest(work / path) == wanted, path)
    for name in ("resolved.json", *(step + "/" + tail for tail in
                                   ("state_in.json", "config.json", "guides/config.json",
                                    "guides/state_in.json", "guides/COMMANDS"))):
        require((old / "run" / name).read_bytes() == (run / name).read_bytes(), name)
    api = load(meta / "guide_api.json")
    original = old / "obstacle.py"
    corrected = chip / "verif/layout/obstacle.py"
    require(original.read_bytes().replace(b"block.getDb()", b"block.getDataBase()") ==
            corrected.read_bytes() and digest(original) != digest(corrected), "Adapter")
    logfile = Path(step) / "guides/mimic-avoidsram.log"
    error = old / "run" / logfile
    require("has no attribute 'getDb'" in error.read_text() and
            (old / "evidence/exit.code").read_text().strip() == "1", "Missing original error")
    start, end = ((old / "evidence" / key).read_text().strip() for key in ("start", "end"))
    resume = (meta / "resume47").read_text().strip()
    require(start < end < resume, "Order")
    require(digest(chip / "audit_guides.py") == digest(HERE / "audit_guides.py"), "Different audit")
    report = load(chip / "guides.json")
    for key, row in report.items():
        db, = run.glob("*-" + key + "/state_out.json")
        require(row["sha256"] == digest(Path(load(db)["odb"])), "Different database")
        require(row["unguided_signal_terminals"] == {"ena": 1}, "Unguided nets")
        require(row["guided"]["SIGNAL"] + row["guided"]["CLOCK"] + 3 == row["nets"], "Counts")
    after = report["project-repairrouting/guides"]
    require(len(report) == 3 and not after["sram_interior"] and
            after == report["openroad-resizertimingpostgrt"], "Guide inputs changed")
    require(digest(Path(load(target / "state_in.json")["odb"])) == after["sha256"] and
            "Rerouted guides on 0 nets" in (run / logfile).read_text(), "Unexpected guide change")
    return dict(src=source(work), settings=clock_rule.settings(work), initial_start=start,
                error_end=end, resumed=resume, initial_exit=1, error_log_sha256=digest(error),
                resume_step=step, checkpoint_sha256=manifest["archive"], inputs=len(manifest["files"]),
                resolved_sha256=digest(run / "resolved.json"), adapter=api, before=digest(original),
                corrected=digest(corrected), audit_sha256=digest(HERE / "audit_guides.py"),
                guide_log_sha256=digest(run / logfile), readback=report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    print(json.dumps(verify(p.parse_args().work.resolve()), indent=2))
