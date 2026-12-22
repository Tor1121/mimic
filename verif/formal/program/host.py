"""Replay the two measured exceptions with the Python model and Verilog."""
from pathlib import Path
import subprocess
import tempfile

from replay import HERE, ROOT, Mimic, R

NOP = 0xA042


def replay(delay):
    machine = Mimic()
    sm = machine.sm[0]
    sm.execctrl = 1 << 12  # wrap from address 1 to 0
    machine.imem[0][:2] = [0xBF42, NOP] if delay else [0x8080, 0x8080]
    machine.step(bus=("w", R.CTRL, 1))
    if delay:
        # Stop after one pulse. The forced word runs while disabled.
        machine.step(bus=("w", R.CTRL, 0))
        assert (sm.pc, sm.delay) == (1, 31)
        machine.step(bus=("w", R.SM_BASE + R.SM_INSTR, NOP))
        assert sm.forced and sm.delay == 0
        machine.step(bus=("w", R.CTRL, 1))
        assert not sm.forced and sm.pc == 1 and sm.delay == 0
        machine.step()
    else:
        machine.step()
        assert sm.pc == 1
        machine.step(bus=("w", R.CTRL, 1 | (1 << R.CTRL_SM_RESTART_LSB)))
        assert sm.osr_cnt == 32
    assert (sm.pc, sm.delay) == (0, 0)
    print("INJECT-DELAY" if delay else "RESTART-EDGE", "Python PC=0 delay=0", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        sim = Path(tmp) / "sim"
        defines = ["-DDELAY_TRACE"] if delay else []
        subprocess.run(["iverilog", "-g2012", *defines, "-s", "replay_host", "-o", sim,
                        HERE / "reference.sv", HERE / "host.sv", ROOT / "src/mimic_sm.v"],
                       check=True)
        subprocess.run(["vvp", sim], check=True)


if __name__ == "__main__":
    replay(False)
    replay(True)
