"""Continue the frozen layout at detailed routing after a hold repair."""
from pathlib import Path

from librelane.steps import Odb, Step
from librelane.steps.openroad import GlobalRouting, OpenROADStep


@Step.factory.register()
class Restore(Odb.AddRoutingObstructions):
    id = "Project.RestoreObstructions"
    name = "Restore routing obstructions removed after the first route"


@Step.factory.register()
class Delay(OpenROADStep):
    id = "Project.HoldReserve"
    name = "Lengthen short data paths at fixed placement"
    config_vars = GlobalRouting.config_vars

    def get_script_path(self):
        return str(Path(__file__).with_name("reserve.tcl"))
