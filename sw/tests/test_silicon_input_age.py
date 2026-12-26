"""Rehearse verif/silicon/pio_input_age.py on the model, with and without
the extra input clock of PIO_COMPAT."""
import contextlib
import io
import pathlib
import sys
import types
from unittest.mock import patch

from mimic import regs as R
from test_silicon_irq_release import Registers

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "verif" / "silicon" / "pio_input_age.py"
EXPECTED = SCRIPT.with_name("pio_input_age_expected.txt")


def run(compat):
    regs, out = Registers(compat), io.StringIO()

    def sleep_us(_):
        for _ in range(200):
            regs.chip.step(regs.chip.pads_out)

    machine = types.SimpleNamespace(mem32=regs, freq=lambda: 0)
    with patch.dict(sys.modules, machine=machine), patch("time.sleep_us", sleep_us, create=True), \
            contextlib.redirect_stdout(out):
        exec(compile(SCRIPT.read_text(), str(SCRIPT), "exec"), {"__name__": "rehearsal"})
    return [line for line in out.getvalue().splitlines() if not line.startswith("#")]


def test_the_two_rehearsals_are_the_ones_written_down():
    text, found = EXPECTED.read_text(), {}
    for line in text.splitlines():
        if line.startswith("## "):
            name = line[3:]
            found[name] = []
        elif line and not line.startswith("#"):
            found[name].append(line)
    measured = 1 << R.PIO_COMPAT_MEASURED_LSB
    assert found == {"as the chip reads": run(measured),
                     "with INPUT_STAGE": run(measured | 1 << R.PIO_COMPAT_INPUT_STAGE_LSB)}
