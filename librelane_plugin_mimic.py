"""This project's own step for the LibreLane flow.

LibreLane loads every module on its path whose name begins with
`librelane_plugin_`, and a step registered there can be named in
src/config.json. The power stripes over the memory macro are laid by Tiny
Tapeout's step (librelane_plugin_sram_pdn.py, beside this file). The one
step here runs straight after it and asks OpenROAD's power-grid check
again, on the grid as it then is.
"""
import os
from glob import glob

from librelane.common import aggregate_metrics
from librelane.steps import Step
from librelane.steps.openroad import OpenROADStep, get_psm_error_count


@Step.factory.register()
class CheckPowerGrid(OpenROADStep):
    """
    OpenROAD's power-grid check on the grid as it is after the stripes over
    the macro are back, counted as the flow's own power-grid step counts
    it. The flow's count is taken before that, when the macro is not
    connected at all.
    """

    id = "Mimic.CheckPowerGrid"
    name = "Power Grid Check after the Stripes over Macros"

    outputs = []

    def get_script_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "flow", "check_power_grid.tcl")

    def run(self, state_in, **kwargs):
        views_updates, metrics_updates = super().run(state_in, **kwargs)
        for report in glob(os.path.join(self.step_dir, "*-grid-errors.rpt")):
            net = os.path.basename(report).split("-", maxsplit=1)[0]
            with open(report, encoding="utf8") as f:
                metrics_updates[f"design__power_grid_violation__count__net:{net}"] = get_psm_error_count(f)
        return views_updates, aggregate_metrics(
            metrics_updates, {"design__power_grid_violation__count": (0, lambda x: sum(x))})
