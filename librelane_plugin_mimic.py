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
from typing import List, Optional

from librelane.config import Variable
from librelane.steps import Step
from librelane.steps.odb import OdbpyStep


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
