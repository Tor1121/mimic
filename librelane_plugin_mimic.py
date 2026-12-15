"""Mimic's LibreLane checks of the power stripes over the store."""
import os
from glob import glob
from pathlib import Path
from tempfile import TemporaryDirectory

from librelane.common import TclUtils, aggregate_metrics
from librelane.logging import info
from librelane.steps import Step, StepError
from librelane.steps.magic import SpiceExtraction
from librelane.steps.openroad import IRDropReport, OpenROADStep, get_psm_error_count

from flow.trim_macro_lef import TrimError, trim
from verif.layout.macro_supply import make_map

FLOW = Path(__file__).resolve().parent / "flow"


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
        return str(FLOW / "check_power_grid.tcl")

    def run(self, state_in, **kwargs):
        views_updates, metrics_updates = super().run(state_in, **kwargs)
        for report in glob(os.path.join(self.step_dir, "*-grid-errors.rpt")):
            net = os.path.basename(report).split("-", maxsplit=1)[0]
            with open(report, encoding="utf8") as f:
                metrics_updates[f"design__power_grid_violation__count__net:{net}"] = get_psm_error_count(f)
        return views_updates, aggregate_metrics(
            metrics_updates, {"design__power_grid_violation__count": (0, lambda x: sum(x))})


class SRAMView:
    """Make the check copy from this build's LEF and GDS. Never publish it
    as a flow output or change the macro in the configuration."""

    def run(self, state_in, **kwargs):
        (macro,) = self.config["MACROS"].values()
        (lef,), (gds,) = macro.lef, macro.gds
        try:
            text, removed = trim(Path(lef).read_text(), make_map(lef, gds))
        except TrimError as e:
            raise StepError(str(e)) from e
        info(f"Cut {len(removed)} empty pieces from the Metal4 obstruction for this check.")
        kwargs, env = self.extract_env(kwargs)
        with TemporaryDirectory(dir=self.step_dir) as directory:
            copy = Path(directory) / "mimic_check.lef"
            copy.write_text(text)
            return super().run(state_in, env=dict(env, MIMIC_CHECK_LEF=str(copy)), **kwargs)


class OpenROADView(SRAMView):
    """Run the original report and count its errors as before. Neither
    report writes a database, so the next step reads the original one."""

    def prepare_env(self, env, state):
        env = super().prepare_env(env, state)
        (macro,) = self.config["MACROS"].values()
        (env["MIMIC_INSTANCE"],) = macro.instances
        env["_MIMIC_REPORT"] = super().get_script_path()
        return env

    def get_script_path(self):
        return str(FLOW / "sram_check.tcl")


@Step.factory.register()
class SRAMCheckPowerGrid(OpenROADView, CheckPowerGrid):
    id = "Mimic.SRAMCheckPowerGrid"


@Step.factory.register()
class SRAMIRDropReport(OpenROADView, IRDropReport):
    id = "Mimic.OpenROAD.IRDropReport"


@Step.factory.register()
class SRAMSpiceExtraction(SRAMView, SpiceExtraction):
    """Magic builds its own cells from LEF and DEF. Give only this
    extraction the check master, under the name used by the DEF."""

    id = "Mimic.Magic.SpiceExtraction"

    def prepare_env(self, env, state):
        env = super().prepare_env(env, state)
        env["MACRO_LEFS"] = TclUtils.join([env["MIMIC_CHECK_LEF"]])
        return env
