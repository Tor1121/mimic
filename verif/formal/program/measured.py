"""Replay first-tick MEASURED counterexamples through the register bus."""
import subprocess
import tempfile
from pathlib import Path

from replay import HERE, ROOT, Mimic, R


def replay(sim, index, word, expected, execctrl=R.EXECCTRL_RESET, pinctrl=R.PINCTRL_RESET):
    machine = Mimic()
    machine.write(R.PIO_COMPAT, 0x40)
    machine.write(R.IMEM_DATA, word)
    machine.write(R.sm_reg(index, R.SM_EXECCTRL), execctrl)
    machine.write(R.sm_reg(index, R.SM_PINCTRL), pinctrl)
    machine.write(R.CTRL, 1 << (R.CTRL_SM_RESTART_LSB + index))
    machine.write(R.CTRL, 1 << index)
    sm = machine.sm[index]
    assert (machine.pio_compat, sm.pc, sm.delay, sm.extctrl, machine.irq) == (0x40, 0, 0, 0, 0)
    machine.step()
    e = machine.last[index]
    assert e.evaluated and e.instr == word and not e.pop
    result = (e.push, e.stalled, e.txstall, sm.pc, sm.delay, sm.phase, machine.irq, machine.pad_out)
    assert result == expected, (word, result)
    assert list(machine.fifo[index].rx) == ([0] if e.push else [])
    print(f"SM{index} {word:04x} Python  push={int(e.push)} stall={int(e.stalled)} txstall={int(e.txstall)} "
          f"PC={sm.pc} delay={sm.delay} waiting={int(sm.phase)} IRQ={machine.irq:02x} "
          f"pads={machine.pad_out:04x}", flush=True)
    subprocess.run(["vvp", sim, f"+word={word:04x}", f"+execctrl={execctrl:08x}",
                    f"+pinctrl={pinctrl:08x}"], check=True)


if __name__ == "__main__":
    src = ROOT / "src"
    modules = "core sm fifo cfg seq crc mrx store".split()
    with tempfile.TemporaryDirectory() as tmp:
        sim = Path(tmp) / "measured"
        for index in range(4):
            subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "measured_replay",
                            f"-Pmeasured_replay.ID={index}", "-o", sim,
                            HERE / "measured.sv", HERE / "reference.sv",
                            *(src / f"mimic_{m}.v" for m in modules)], check=True)
            # First-issue witnesses with the reset configuration and empty queues.
            if index < 2:
                replay(sim, index, 0x9F30, (1, 0, 0, 1, 31, 0, 0, 0))
            else:
                replay(sim, index, 0xDF21, (0, 0, 0, 1, 31, 1, 2, 0))
            if index == 0:
                # Indexed PULL at reset settings and IRQ WAIT 4 SIDE 1 [1].
                replay(sim, index, 0x9FA8, (0, 1, 1, 0, 0, 0, 0, 0))
                replay(sim, index, 0xD924, (0, 0, 0, 1, 1, 1, 16, 1), 0x4001F000, 0x40000000)
