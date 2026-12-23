# SPDX-License-Identifier: Apache-2.0
"""Check a replay against the original pre-repair reports. No signoff credit."""
from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

from clock_rule import need, sha, settings, skew


def confirmation(work, archive):
    chip = work / "chip"
    step = chip / "runs/wokwi/47-project-repairrouting"
    original = chip / "interrupted-sta" / step.name
    run, = step.glob("tmp*/runs/wokwi")
    sta = run / "09-openroad-stapostpnr"
    metrics = json.loads((original / "trial-metrics.json").read_bytes())
    need(metrics == json.loads((step / "trial-metrics.json").read_bytes()) ==
         json.loads((run / "final/metrics.json").read_bytes()) ==
         json.loads((sta / "state_out.json").read_bytes())["metrics"], "Different metrics")
    reports = {}
    with subprocess.Popen(["zstd", "-dc", archive], stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for member in tar:
                name = member.name
                need(member.isfile() and not Path(name).is_absolute() and ".." not in Path(name).parts
                     and name not in reports, name)
                with tar.extractfile(member) as f:
                    reports[name] = hashlib.file_digest(f, "sha256").hexdigest()
                need(sha(sta / name) == reports[name], "Different report " + name)
        proc.stdout.read()
        need(proc.wait() == 0, "Damaged reports")
    config = json.loads((sta / "config.json").read_bytes())
    expected = {c + "/" + tail for c in config["STA_CORNERS"] for tail in (
        "ws.min.rpt", "ws.max.rpt", "skew.min.rpt", "skew.max.rpt", "clock.rpt", "sta.log")}
    need(set(reports) == expected and len(reports) == 18, "Missing timing reports")
    timing = {}
    for corner in sorted(config["STA_CORNERS"]):
        folder = sta / corner
        clock = skew(folder, corner, metrics, metrics)
        record = {}
        for check, mode in (("setup", "max"), ("hold", "min")):
            line = (folder / f"ws.{mode}.rpt").read_text().strip().splitlines()[-1]
            label, value = line.split(": ")
            need(label == corner and float(value) == metrics[f"timing__{check}__ws__corner:{corner}"],
                 "Different slack")
            record[check + "_ns"] = float(value)
            record[check + "_skew_ns"] = clock[check + "_ns"]
        timing[corner] = record
    return dict(scope="Replayed provisional extraction only. Before gate sizing and final routing.",
                settings=settings(work), archive=sha(archive), metrics_sha256=sha(original / "trial-metrics.json"),
                replayed_metrics_sha256=sha(run / "final/metrics.json"), matched_metrics=len(metrics),
                original_and_replayed=timing, matched_reports=reports)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(confirmation(args.work.resolve(), args.archive), indent=2))
