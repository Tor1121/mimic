"""A step for the optional post-route pass in verif/layout/repair.py."""

from pathlib import Path

from librelane.config import Variable
from librelane.steps import Step
from librelane.steps.openroad import GlobalRouting, OpenROADStep


@Step.factory.register()
class SplitLongNets(OpenROADStep):
    id = "Mimic.SplitLongNets"
    name = "Buffer nets over the library limits"
    config_vars = GlobalRouting.config_vars + [
        Variable("MIMIC_HOLD_PINS", list[str], "Data inputs needing a delay cell."),
        Variable("MIMIC_REPAIR_NETS", list[str], "Signals to split after extraction."),
        Variable("MIMIC_REPAIR_SIZES", list[str], "Instances with old and new drive cells.")
    ]

    def get_script_path(self):
        return str(Path(__file__).with_name("mimic_repair.tcl"))
