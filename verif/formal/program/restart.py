"""Replay restart.vcd through the register bus in Python and Verilog."""
from pathlib import Path
import subprocess
import tempfile

from word_formats import exceptions
from replay import HERE, ROOT, Mimic, R


def replay_restart():
    machine = Mimic()
    word = 0x80A0
    assert not tuple(exceptions(word))
    for address, data in (
        (R.IMEM_DATA, word), (R.SM_BASE + R.SM_CLKDIV, 1024 << 16),
        (R.SM_BASE + R.SM_TXF, 1), (R.CTRL, 1 << R.CTRL_CLKDIV_RESTART_LSB),
        (R.CTRL, 1),
    ):
        machine.step(bus=("w", address, data))
        for _ in range(511):
            machine.step()
            assert not machine.last[0].evaluated

    # The first pulse after divider restart occurs while still disabled.
    machine.step()
    assert not machine.last[0].evaluated
    sm = machine.sm[0]
    assert (sm.div_cnt, sm.pc, sm.osr, sm.osr_cnt, sm.extctrl) == (0, 0, 0, 32, 0)
    assert list(machine.fifo[0].tx) == [1]
    machine.step(bus=("w", R.CTRL, 1 | (1 << R.CTRL_SM_RESTART_LSB)))
    effect = machine.last[0]
    assert effect.instr == word and effect.pop and not effect.stalled
    print(f"Python  pop=1 PC={sm.pc} OSR={sm.osr} count={sm.osr_cnt} "
          f"TX level={len(machine.fifo[0].tx)}", flush=True)
    assert (sm.pc, sm.osr, sm.osr_cnt, machine.fifo[0].tx_empty) == (1, 1, 32, True)

    src = ROOT / "src"
    modules = "core sm fifo cfg seq crc mrx store".split()
    with tempfile.TemporaryDirectory() as directory:
        sim = Path(directory) / "sim"
        subprocess.run(["iverilog", "-g2012", "-DCANCEL_ON_RESTART", "-I", src, "-s", "restart_replay",
                        "-o", sim, HERE / "reference.sv", HERE / "restart.sv",
                        *(src / f"mimic_{m}.v" for m in modules)], check=True)
        subprocess.run(["vvp", sim], check=True)


if __name__ == "__main__":
    replay_restart()
