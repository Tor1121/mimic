# SPDX-License-Identifier: Apache-2.0
"""Set initial locations only. The standard placer and all checks follow."""
import json
from pathlib import Path
import shutil

from librelane.state import DesignFormat
from librelane.steps import Step,StepError
from librelane.steps.openroad import OpenROADStep

from mimic_hint import hints

ROOT=Path(__file__).resolve().parent/"mimic_hint"


@Step.factory.register()
class SeedGroups(OpenROADStep):
    id="Mimic.SeedGroups"
    name="Set movable starting positions for global placement"
    inputs=[DesignFormat.ODB,DesignFormat.DEF]
    outputs=[DesignFormat.ODB,DesignFormat.DEF]

    def get_script_path(self):
        return str(ROOT/"groups.tcl")

    def run(self,state_in,**kwargs):
        work=Path(self.step_dir)
        before=Path(state_in[DesignFormat.DEF])
        cell_lef,=self.config["CELL_LEFS"]
        if state_in.metrics.get("design__power_grid_violation__count")!=0:
            raise StepError("Missing earlier power grid check")
        coords=hints.reconstruct(ROOT,before,Path(cell_lef))
        (work/"measure").mkdir()
        shutil.copyfile(ROOT/"seed.tcl",work/"measure/seed.tcl")
        (work/"seed.txt").write_text(coords)
        views,metrics=super().run(state_in,**kwargs)
        receipt=hints.verify(before,Path(views[DesignFormat.DEF]),coords)
        (work/"positions.json").write_text(json.dumps(receipt,indent=2)+"\n")
        return views,metrics
