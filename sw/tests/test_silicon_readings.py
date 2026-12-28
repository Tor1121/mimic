"""The chip's model against what a Pico W answered, clock for clock.

The scripts of verif/silicon ran on a real RP2040. Here the same scripts run
with the model in its place, with PIO_COMPAT's MEASURED and INPUT_STAGE, and
must print the same lines. Nothing is shifted or fitted.

    python3 sw/tests/test_silicon_readings.py      every case, five minutes
"""
import contextlib
import io
import pathlib
import sys
import types
from unittest.mock import patch

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from mimic import regs as R
from test_silicon_irq_release import Registers

SILICON = pathlib.Path(__file__).resolve().parents[2] / "verif" / "silicon"
PICO = 1 << R.PIO_COMPAT_MEASURED_LSB | 1 << R.PIO_COMPAT_INPUT_STAGE_LSB


def first():
    return (SILICON / "pio_machines.py").read_text()


def second():
    # as random_second.py puts it together for the board
    one = first()
    read = one[one.index("def read_sm"):one.index("def one(")]
    return (SILICON / "pio_second.py").read_text() + "\n\n" + read + one[one.index("def main("):]


def run(source, compat, cases=None):
    regs, out = Registers(compat), io.StringIO()
    regs.GLOBAL = {**regs.GLOBAL, 0x3C: R.DBG_PADOUT, 0x40: R.DBG_PADOE}

    def sleep_us(_):
        for _ in range(400):
            regs.chip.step(regs.chip.pads_out & regs.chip.pads_oe)

    machine = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000,
                                    disable_irq=lambda: None, enable_irq=lambda key: None)
    with patch.dict(sys.modules, machine=machine), patch("time.sleep_us", sleep_us, create=True), \
            contextlib.redirect_stdout(out):
        scope = {"__name__": "offline"}
        exec(compile(source, "board", "exec"), scope)
        if cases is not None:
            scope["main"](cases)
    return [line for line in out.getvalue().splitlines() if not line.startswith("#")]


def pico(name, cases=None):
    lines = [x for x in (SILICON / name).read_text().splitlines() if x and not x.startswith("#")]
    return lines if cases is None else [x for x in lines if int(x.split()[0]) in cases]


def differing(source, name, cases, compat=PICO):
    got = run(source, compat, cases)
    want = pico(name, cases)
    assert len(got) == len(want) == 2 * len(cases)
    return {a.split()[0] for a, b in zip(got, want) if a != b}


SETS = {"machines-2026-12-26.txt": first, "second-2026-12-26.txt": second}


@pytest.mark.parametrize("name", SETS)
def test_random_pairs_of_programs(name):
    assert not differing(SETS[name](), name, range(-1, 160))


@pytest.mark.parametrize("name", SETS)
def test_the_settings_are_needed(name):
    """With the settings off, or only one of them on, many pairs differ."""
    for compat in (0, 1 << R.PIO_COMPAT_MEASURED_LSB, 1 << R.PIO_COMPAT_INPUT_STAGE_LSB):
        assert len(differing(SETS[name](), name, range(-1, 24), compat)) > 12


def test_when_each_instruction_sees_a_pin():
    source = (SILICON / "pio_input_age.py").read_text()
    assert run(source, PICO) == pico("pio_input_age-2026-12-26.txt")
    assert run(source, 1 << R.PIO_COMPAT_MEASURED_LSB) != pico("pio_input_age-2026-12-26.txt")


def test_release_of_irq_wait():
    source = (SILICON / "pio_irq_release.py").read_text()
    assert run(source, PICO) == pico("pio_irq_release-2026-12-25.txt")


if __name__ == "__main__":
    for name, source in SETS.items():
        print(name, len(differing(source(), name, range(-1, 2048))), "of 2048 pairs differ", flush=True)
