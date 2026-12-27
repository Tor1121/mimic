"""One process per negative control. Run with -p pico_faults -k compat50."""
import os
from pathlib import Path

from mimic import model, sim, store

# Change the behavior, leaving the register and its readback alone.
FAULTS = {
    "input": [("phys = self.input_stage", "pass")],
    "divider": [("sm.div_late if self.measured else total >> 8", "total >> 8")],
    "exec": [("(exec_new is not None and not self.measured) or skip", "exec_new is not None or skip")],
    "refill": [("out_past = self.measured", "out_past = False")],
    "irq": [("if self.measured and sm.phase", "if False and sm.phase"),
            ("elif sm.phase and not self.measured:", "elif sm.phase:"),
            ("if self.measured:\n                            nxt", "if False:\n                            nxt")],
}


def pytest_configure():
    name = os.environ["PICO_FAULT"]
    source = Path(model.__file__).read_text()
    for old, new in FAULTS[name]:
        assert source.count(old) == (2 if old.startswith("if self.measured and sm.phase") else 1), old
        source = source.replace(old, new)
    namespace = dict(__package__="mimic", __name__="mimic.model")
    exec(compile(source, name, "exec"), namespace)
    store.Mimic = sim.Mimic = namespace["Mimic"]
