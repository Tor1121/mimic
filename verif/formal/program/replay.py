"""Reproduce first.vcd in both implementations. Success means the bug is present."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "sw"))
from mimic import regs as R
from mimic.model import Mimic


def replay(word):
    machine = Mimic()
    machine.write(R.IMEM_DATA, word)
    machine.write(R.CTRL, 1)
    sm = machine.sm[0]
    assert (machine.fdebug, sm.extctrl, sm.pc, sm.osr_cnt) == (0, 0, 0, 32)
    assert machine.fifo[0].tx_empty

    machine.step()
    effect = machine.last[0]
    assert effect.evaluated and effect.instr == word
    assert not effect.stalled and not effect.pop
    debug = machine.fdebug
    print(f"Python  PC={sm.pc} OSR={sm.osr:08x} count={sm.osr_cnt} "
          f"delay={sm.delay} FDEBUG={debug:08x}", flush=True)
    assert (sm.pc, sm.osr, sm.osr_cnt, sm.delay) == (1, 0, 0, 31)
    assert machine.read(R.FDEBUG) == debug  # the read itself advances another clock

    src = ROOT / "src"
    modules = "core sm fifo cfg seq crc mrx store".split()
    with tempfile.TemporaryDirectory() as directory:
        sim = Path(directory) / "sim"
        subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "replay", "-o", sim,
                        HERE / "replay.sv", *(src / f"mimic_{m}.v" for m in modules)], check=True)
        subprocess.run(["vvp", sim, f"+word={word:04x}"], check=True)
    assert debug == 0x01000000, "Python no longer reproduces the saved failure"
    print("Reproduced the mismatch. The written rule predicts FDEBUG=00000000.")


if __name__ == "__main__":
    replay(0x9FC0)  # compare.fetched at step 1 of first.vcd
