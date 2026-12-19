"""Check a diagnostic extraction against the failed build's provisional routing metrics."""
import argparse
import hashlib
import json
from pathlib import Path

from measure import KEYS, measurements, read, settings, step


def compare(probe, row):
    """Exact match required, including the signs of the original margins."""
    values = {}
    for field, key in KEYS.items():
        if probe[key] != row[field]:
            raise ValueError(f"Diagnostic {field} differs from the failed run")
        values[field] = probe[key]
    return values


def check(failed, diagnostic, placement=None):
    stage = step(failed, "project-repairrouting")
    if (stage / "state_out.json").is_file():
        raise ValueError("Repair succeeded. Use the actual final route")
    actual = settings(failed)
    replay = settings(diagnostic)
    for key in ("DESIGN_NAME", "PL_TARGET_DENSITY_PCT", "CLOCK_PERIOD"):
        if actual[key] != replay[key]:
            raise ValueError(f"Different {key} in the original and diagnostic runs")
    probe = read(stage / "trial-metrics.json")
    row = measurements(diagnostic, placement_run=placement or failed)
    values = compare(json.loads(probe), row)
    return dict(row, scope="diagnostic_through_ir", stopped_at="Project.RepairRouting",
                diagnostic=dict(trial_metrics_sha256=hashlib.sha256(probe).hexdigest(),
                                trial_values=values))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("failed", type=Path, help="Original runs/wokwi directory")
    parser.add_argument("diagnostic", type=Path, help="Rerun through IR with no repair")
    parser.add_argument("--placement-run", type=Path, help="Separate placement directory if resumed")
    args = parser.parse_args()
    print(json.dumps(check(args.failed, args.diagnostic, args.placement_run), indent=2))
