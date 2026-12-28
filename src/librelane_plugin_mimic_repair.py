"""Use this build's extracted delays to select repairs before the final route."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from librelane.config import Variable
from librelane.state import DesignFormat
from librelane.steps import Odb, OpenROAD, Step, StepError
from librelane.steps.openroad import GlobalRouting, OpenROADStep
from librelane.steps.odb import OdbpyStep
from shutil import copyfile

from verif.layout.repair import plan, settings, verify_buffers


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


# Run a provisional route with the same tools and corners as Classic. Its
# reports are inputs to the repair. Only the outer flow supplies final views,
# runs the checkers and produces GDS.
_PROBE = (
    OpenROAD.DetailedRouting, Odb.RemoveRoutingObstructions, OpenROAD.CheckAntennas,
    Odb.ReportDisconnectedPins, Odb.ReportWireLength, OpenROAD.FillInsertion,
    Odb.CellFrequencyTables, OpenROAD.RCX, OpenROAD.STAPostPNR,
)


@Step.factory.register()
class AvoidSRAM(OdbpyStep):
    id = "Mimic.AvoidSRAM"
    name = "Guide through traffic around the SRAM"
    outputs = [DesignFormat.ODB]

    def get_script_path(self):
        return str(Path(__file__).resolve().parents[1] / "verif/layout/obstacle.py")


@Step.factory.register()
class RepairRouting(Step):
    id = "Project.RepairRouting"
    name = "Measure and repair routing before final extraction"
    inputs = OpenROAD.DetailedRouting.inputs
    outputs = SplitLongNets.outputs
    # No external net, pin or cell lists are configuration variables here.
    config_vars = list({v.name: v for cls in (*_PROBE, GlobalRouting) for v in cls.config_vars}.values())

    def guided(self, state, label):
        step = AvoidSRAM(self.config, state)
        return step.start(toolbox=self.toolbox, step_dir=str(Path(self.step_dir) / label))

    def finish(self, state, views):
        guided = self.guided(state, "guides-final")
        views[DesignFormat.ODB] = guided[DesignFormat.ODB]
        return views, {}

    def probe(self, state, build, label):
        run = build / "runs" / "wokwi"
        for i, cls in enumerate(_PROBE, 1):
            step = cls(self.config, state)
            directory = run / f"{i:02}-{step.id.lower().replace('.', '-')}"
            try:
                state = step.start(toolbox=self.toolbox, step_dir=str(directory))
            finally:
                if cls in (OpenROAD.DetailedRouting, OpenROAD.STAPostPNR):
                    dest = Path(self.step_dir) / f"{label}-{directory.name}"
                    dest.mkdir()
                    for pattern in ("state_*.json", "*.log", "config.json", "runtime.txt"):
                        for file in directory.glob(pattern):
                            copyfile(file, dest / file.name)
            if cls is OpenROAD.DetailedRouting:
                routed = state  # before removing obstructions, filling and extracting
        state.save_snapshot(str(run / "final"))
        # Retain the evidence for selection, separately from final metrics.
        metrics = run / "final" / "metrics.json"
        (Path(self.step_dir) / f"{label}-metrics.json").write_bytes(metrics.read_bytes())
        return routed

    def run(self, state_in, **kwargs):
        if self.config["STD_CELL_LIBRARY"] != "sg13cmos5l_stdcell":
            raise StepError("Expected the sg13cmos5l standard cell library")
        output = Path(self.step_dir)
        state, views = state_in, {}
        # Routing the first repairs moves other wires, and a path that nobody
        # looked at can become the slowest. So measure and repair twice.
        for label in ("probe", "again"):
            with TemporaryDirectory(dir=output) as scratch:
                build = Path(scratch)
                routed = self.probe(self.guided(state, f"guides-{label}"), build, label)
                nets, sizes, delays = plan(build, strengthen=True, hold=True, follow=True)
                options = settings(nets, sizes, delays)
                (output / f"{label}-repairs.json").write_text(json.dumps(options, indent=2) + "\n")
                if not nets and not sizes:
                    break
                split = SplitLongNets(self.config, routed, **options)
                state = split.start(toolbox=self.toolbox, step_dir=str(output / f"{label}-apply"))
                before = Path(routed[DesignFormat.NETLIST]).read_text()
                after = Path(state[DesignFormat.NETLIST]).read_text()
                verify_buffers(before, after, nets, sizes, delays)
                views = {fmt: state[fmt] for fmt in self.outputs}
        # Keep only the changes to the design. Detailed routing and STA
        # in the outer flow will compute all the actual violation counts.
        return self.finish(state, views)
