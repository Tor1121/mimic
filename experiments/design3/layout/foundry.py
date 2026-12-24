# SPDX-License-Identifier: Apache-2.0
"""The one extra check after restoring the stripes, using the current database."""
from pathlib import Path

from librelane.common import aggregate_metrics
from librelane.steps import Step, StepError
from librelane.steps.openroad import OpenROADStep, get_psm_error_count


@Step.factory.register()
class CheckPowerGrid(OpenROADStep):
    id = "Mimic.CheckPowerGrid"
    name = "Power Grid Check after the Stripes over Macros"
    outputs = []

    def get_script_path(self):
        return str(Path(__file__).resolve().parent / "flow/check_power_grid.tcl")

    def run(self, state_in, **kwargs):
        views, metrics = super().run(state_in, **kwargs)
        reports = sorted(Path(self.step_dir).glob("*-grid-errors.rpt"))
        if [f.name for f in reports] != ["VGND-grid-errors.rpt", "VPWR-grid-errors.rpt"]:
            raise StepError("Expected both supply checks")
        key = "design__power_grid_violation__count"
        for report in reports:
            net = report.name.split("-")[0]
            with report.open(encoding="utf8") as stream:
                violations = get_psm_error_count(stream)
            if any(a.code == "PSM-0025" and a.message.startswith(net)
                   for a in (self.alerts or [])):
                raise StepError(f"Missing power shapes on {net}")
            metrics[key + "__net:" + net] = violations
        return views, aggregate_metrics(metrics, {key: (0, sum)})
