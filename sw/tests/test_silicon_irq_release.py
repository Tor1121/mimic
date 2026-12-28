"""Rehearse verif/silicon/pio_irq_release.py with the model in the Pico's place.

The script reads and writes the RP2040's registers and nothing else. Here
those reach the model with PIO_COMPAT's MEASURED bit, so that a mistake in
the script shows before anybody runs it, and what the model says is kept in
pio_irq_release_expected.txt, written before the first run on a Pico.
"""
import contextlib
import io
import pathlib
import sys
import types

from mimic import regs as R
from mimic.model import Mimic

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "verif" / "silicon" / "pio_irq_release.py"
EXPECTED = SCRIPT.with_name("pio_irq_release_expected.txt")
PICO = SCRIPT.with_name("pio_irq_release-2026-12-25.txt")         # what a Pico W answered
BASE = 0x50200000


class Registers:
    """machine.mem32 for PIO0 and the pins' function registers."""
    GLOBAL = {0x00: R.CTRL, 0x0C: R.FLEVEL, 0x30: R.IRQ, 0x34: R.IRQ_FORCE}
    MACHINE = [R.SM_CLKDIV, R.SM_EXECCTRL, R.SM_SHIFTCTRL, R.SM_ADDR, R.SM_INSTR, R.SM_PINCTRL]

    def __init__(self, compat):
        self.chip, self.pads = Mimic(), {}
        self.chip.write(R.PIO_COMPAT, compat)

    def access(self, *bus):
        for _ in range(4):                      # a processor is slower than one clock per access
            self.chip.step(self.chip.pads_out)
        return self.chip.step(self.chip.pads_out, bus)

    def where(self, address):
        at = address - BASE
        if at in self.GLOBAL:
            return self.GLOBAL[at]
        if 0x10 <= at < 0x30:
            return R.sm_reg((at >> 2) & 3, R.SM_TXF if at < 0x20 else R.SM_RXF)
        sm, name = divmod(at - 0xC8, 0x18)
        return R.sm_reg(sm, self.MACHINE[name // 4])

    def __getitem__(self, address):
        if address < BASE:
            return self.pads.get(address, 5)
        return self.access("r", self.where(address))

    def __setitem__(self, address, value):
        if address < BASE:
            self.pads[address] = value
        elif 0x48 <= address - BASE < 0xC8:     # one memory for all machines on the RP2040
            self.access("w", R.IMEM_PTR, 0xF << R.IMEM_PTR_MASK_LSB | (address - BASE - 0x48) // 4)
            self.access("w", R.IMEM_DATA, value)
        else:
            self.access("w", self.where(address), value & 0xFFFFFFFF)


def run(compat):
    chip = types.ModuleType("machine")
    chip.mem32 = Registers(compat)
    chip.freq = lambda: 0
    chip.disable_irq = lambda: None
    chip.enable_irq = lambda key: None
    out, old = io.StringIO(), sys.modules.get("machine")
    sys.modules["machine"] = chip
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(SCRIPT.read_text(), str(SCRIPT), "exec"), {"__name__": "rehearsal"})
    finally:
        if old is None:
            del sys.modules["machine"]
        else:
            sys.modules["machine"] = old
    return [line for line in out.getvalue().splitlines() if not line.startswith("#")]


def rows(path):
    return [line for line in path.read_text().splitlines() if line and not line.startswith("#")]


def on_the_pads(line):
    """A Pico's pins show everything one clock later than the model's."""
    word = line.split()
    if word[0] == "D":
        word[-2:] = [str(int(sample) - 1) for sample in word[-2:]]
    return " ".join(word)


def test_the_model_gives_what_the_pico_gave():
    assert run(1 << R.PIO_COMPAT_MEASURED_LSB) == [on_the_pads(line) for line in rows(PICO)]


def test_the_prediction_was_wrong_in_one_way():
    """Written before the run, and kept: only `irq wait` came out differently."""
    wrong = [a for a, b in zip(rows(EXPECTED), rows(PICO)) if a != on_the_pads(b)]
    assert len(rows(EXPECTED)) == len(rows(PICO)) == 127 and len(wrong) == 27
    assert all(" irq-wait " in line for line in wrong)
