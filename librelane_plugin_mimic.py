"""This project's own step for the LibreLane flow.

LibreLane loads every module on its path whose name begins with
`librelane_plugin_`, and a step registered there can be named in
src/config.json. The one step here runs straight after the flow's
power-grid step (see "substituting_steps" in the configuration) and puts
the tile's power stripes that pdngen cut at the memory macro back, on the
macro's own supply columns. What it does and what stops it is written at
the top of flow/macro_stripes.py.
"""
import os
from glob import glob
from typing import List, Optional

from librelane.common import aggregate_metrics
from librelane.config import Variable
from librelane.steps import Step
from librelane.steps.odb import OdbpyStep
from librelane.steps.openroad import OpenROADStep, get_psm_error_count


@Step.factory.register()
class StripesOverMacros(OdbpyStep):
    """
    Moves each power stripe that the power-grid step cut at a macro onto the
    nearest supply column of that macro, at the column's width and the
    tile's full height, with its connections to the standard-cell rails.
    """

    id = "Mimic.StripesOverMacros"
    name = "Power Stripes over the Supply Columns of Macros"

    config_vars = OdbpyStep.config_vars + [
        Variable(
            "MACRO_STRIPES_MORE",
            Optional[List[str]],
            'More stripes over macros than the ones the power-grid step cut: each "<net> <x>", x being the centre '
            "of a supply column of that net in microns. The step refuses a place that is not such a column.",
        ),
    ]

    def get_script_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "flow", "macro_stripes.py")

    def get_command(self):
        more = []
        for entry in self.config["MACRO_STRIPES_MORE"] or []:
            more += ["--more", entry]
        return super().get_command() + more


@Step.factory.register()
class CheckPowerGrid(OpenROADStep):
    """
    EXPERIMENT (branch exp/trim-lef). OpenROAD's power-grid check on the grid
    as it is after the stripes over the macro are back, counted as the
    flow's own power-grid step counts it. The flow's count is taken before
    that, when the macro is not connected at all.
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
