"""The order of the two repair rounds, with every layout tool replaced by a stub."""

import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]


class Anything:
    """Stands for the parts of LibreLane that these tests do not look at."""
    inputs, outputs, config_vars = [], ["odb", "nl"], []

    def __init__(self, *args, **kwargs):
        pass


def load():
    factory = types.SimpleNamespace(register=lambda: (lambda cls: cls))
    step = type("Step", (Anything,), {"factory": factory})
    parts = {"librelane": {}, "librelane.config": {"Variable": Anything},
             "librelane.state": {"DesignFormat": types.SimpleNamespace(ODB="odb", NETLIST="nl")},
             "librelane.steps": {"Odb": types.SimpleNamespace(**dict.fromkeys(
                 ("RemoveRoutingObstructions", "ReportDisconnectedPins", "ReportWireLength",
                  "CellFrequencyTables"), Anything)),
                 "OpenROAD": types.SimpleNamespace(**dict.fromkeys(
                     ("DetailedRouting", "CheckAntennas", "FillInsertion", "RCX", "STAPostPNR"), Anything)),
                 "Step": step, "StepError": RuntimeError},
             "librelane.steps.openroad": {"GlobalRouting": Anything, "OpenROADStep": step},
             "librelane.steps.odb": {"OdbpyStep": step}}
    before = {name: sys.modules.get(name) for name in parts}
    path = list(sys.path)
    try:
        for name, names in parts.items():
            sys.modules[name] = types.ModuleType(name)
            vars(sys.modules[name]).update(names)
        sys.path.insert(0, str(ROOT))
        module = types.ModuleType("plugin")
        source = ROOT / "src/librelane_plugin_mimic_repair.py"
        module.__file__ = str(source)
        exec(compile(source.read_text(), str(source), "exec"), vars(module))
        return module
    finally:
        sys.path[:] = path
        for name, old in before.items():
            if old is None:
                del sys.modules[name]
            else:
                sys.modules[name] = old


class Rounds(unittest.TestCase):
    def rounds(self, plans):
        """What the step did, for the repairs that each measurement asks for."""
        plugin, done = load(), []
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)

            def state(n):
                (folder / f"{n}.v").write_text(str(n))
                return {"odb": f"db{n}", "nl": str(folder / f"{n}.v"), "n": n}

            class Split:
                outputs = ["odb", "nl"]

                def __init__(self, config, routed, **options):
                    self.n = routed["n"] + 1
                    done.append(("repair", routed["odb"], options["MIMIC_REPAIR_NETS"]))

                def start(self, toolbox, step_dir):
                    return state(self.n)

            def verify(old, new, *what):
                done.append(("compare", old, new))

            plugin.SplitLongNets, plugin.verify_buffers = Split, verify
            asked = iter(plans)
            plugin.plan = lambda build, **kw: (next(asked), {}, {})
            step = plugin.RepairRouting()
            step.config, step.toolbox, step.step_dir = {"STD_CELL_LIBRARY": "sg13cmos5l_stdcell"}, None, str(folder)
            step.outputs = ["odb", "nl"]
            step.guided = lambda s, label: dict(s, odb=s["odb"] + "+" + label)
            step.probe = lambda s, build, label: done.append(("measure", s["odb"])) or s
            views, _ = step.run(state(0))
            saved = [json.loads((folder / f"{label}-repairs.json").read_text())["MIMIC_REPAIR_NETS"]
                     for label in ("probe", "again") if (folder / f"{label}-repairs.json").exists()]
        return done, views, saved

    def test_the_second_round_measures_what_the_first_one_made(self):
        done, views, saved = self.rounds([["a"], ["b"]])
        self.assertEqual(done, [
            ("measure", "db0+guides-probe"), ("repair", "db0+guides-probe", ["a"]), ("compare", "0", "1"),
            ("measure", "db1+guides-again"), ("repair", "db1+guides-again", ["b"]), ("compare", "1", "2")])
        self.assertEqual(views["odb"], "db2+guides-final")
        self.assertEqual(saved, [["a"], ["b"]])

    def test_nothing_left_to_repair_ends_it(self):
        done, views, _ = self.rounds([["a"], []])
        self.assertEqual([d[0] for d in done], ["measure", "repair", "compare", "measure"])
        self.assertEqual(views["odb"], "db1+guides-final")
        done, views, _ = self.rounds([[]])
        self.assertEqual([d[0] for d in done], ["measure"])
        self.assertEqual(views, {"odb": "db0+guides-final"})


if __name__ == "__main__":
    unittest.main()
