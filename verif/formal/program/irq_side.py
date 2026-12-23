"""Replay the D3Y auto programs on the Python model and four-machine RTL."""
import subprocess
import tempfile
from pathlib import Path

from replay import HERE, ROOT, Mimic, R


def replay(sim, dirs, control):
    machine = Mimic()
    # SM0 waits four extra ticks, writes low, releases SM1 and parks.
    # SM1 starts at 4 with optional side 1, then parks at 5.
    lower = 0xE080 if dirs else 0xE000
    release = 0xC004 if control else 0xC044
    high = 0x38C4 if control else 0xD824
    program = (0xA442, lower, release, 3, high, 5)
    setup = [(R.IMEM_DATA, word) for word in program]
    setup += [(R.SM_BASE + R.SM_PINCTRL, 0x04200000),
              (R.SM_BASE + R.SM_STRIDE + R.SM_PINCTRL, 0x48200000),
              (R.SM_BASE + R.SM_STRIDE + R.SM_EXECCTRL, 0x4001F000 | (dirs << 29)),
              (R.SM_BASE + R.SM_STRIDE + R.SM_INSTR, 4)]
    for addr, word in setup:
        machine.step(bus=("w", addr, word))
        machine.step()
        machine.step()
    machine.step(bus=("w", R.CTRL, 0x303))
    assert [sm.pc for sm in machine.sm[:2]] == [0, 4]
    tag = ("dirs" if dirs else "levels") + ("-wait-auto" if control else "-irqwait-auto")
    for tick in range(10):
        machine.step()
        a, b = machine.last[:2]
        attr = "dirs_mask" if dirs else "pins_mask"
        assert getattr(a, attr) == int(tick == 5)
        assert getattr(b, attr) == int(tick <= 7)
        assert (machine.pads_out, machine.pads_oe) == (1 - dirs, dirs)
    assert [sm.pc for sm in machine.sm[:2]] == [3, 5] and machine.irq == 0
    print(f"{tag} Python latch=1", flush=True)
    vector = Path(sim).with_suffix(".hex")
    vector.write_text("".join(f"{addr:02x}{word:08x}\n" for addr, word in setup))
    subprocess.run(["vvp", sim, f"+setup={vector}", f"+dirs={dirs}", f"+control={control}"],
                   check=True)


if __name__ == "__main__":
    src = ROOT / "src"
    modules = "core sm fifo cfg seq crc mrx store".split()
    with tempfile.TemporaryDirectory() as tmp:
        sim = Path(tmp) / "irq"
        subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "irq_replay", "-o", sim,
                        HERE / "irq_replay.sv", HERE / "reference.sv",
                        *(src / f"mimic_{m}.v" for m in modules)], check=True)
        for plane in (0, 1):
            for ordinary in (0, 1):
                replay(sim, plane, ordinary)
