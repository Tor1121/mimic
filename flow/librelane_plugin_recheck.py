"""Read a finished layout into this LibreLane version's own database (flow/recheck.py).

The power-grid and voltage-drop checks need a database. One written by a
newer OpenROAD cannot be read by an older one, so this step makes it again
from the final DEF and the foundry's own LEF files. It changes nothing.

LibreLane finds a plugin only in the directory it runs in. The `dev4` job
copies this file there, so the build itself never loads it.
"""
from pathlib import Path

from librelane.state import DesignFormat
from librelane.steps import Step
from librelane.steps.openroad import OpenROADStep


@Step.factory.register()
class LoadLayout(OpenROADStep):
    id = "Mimic.LoadLayout"
    name = "Read a finished layout"
    inputs = [DesignFormat.DEF]
    outputs = [DesignFormat.ODB]

    def get_script_path(self):
        return str(Path(__file__).resolve().parent / "flow" / "load_layout.tcl")
