"""Two questions that the scored test did not ask. The independent review raised both.

1. The interrupt. In the scored test desk.interrupt() read the signal inside the chip. On
   the chip it reaches output 10 only if the program sets SYSCFG.IRQ_PIN_EN. Here it
   reads what is really on that pin.
2. Both ends at once. If the program pulls a wire low while the request still has it low,
   the level does not change and the scored test sees nothing. Here that is a fail.

    python3 verif/invented/extra.py BUNDLE NUMBER SEED CANDIDATE.py --mode vary --phase 0

The arguments are those of bench.py. The scored files stay as they are: this makes a copy
of chip.py and bench.py, changes these two things in it and runs it, on the model only."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PIN = ("self.host, self.run, self.interrupt = sim.host, sim.run, sim.model.host_irq",
       """self.host, self.run = sim.host, sim.run
        self.interrupt = lambda: sim.model.host_irq() if sim.model.syscfg >> 1 & 1 else \\
            bool(sim.out and sim.out[-1] >> 10 & 1)""")
WATCH = ("    child = Child(candidate, phase, spec.wires, stderr)\n",
         """    child = Child(candidate, phase, spec.wires, stderr)
    low, held, busy, clash, talk, listen = {}, {}, [False], [], requester.step, child.step
    def look(t):
        if busy[0] and any(v == 0 for v in low.values()):
            clash.append(t)
    def talked(t, changes, wake):
        out, after = talk(t, changes, wake)
        held.update(out)
        busy[0] = bool(requester.queue) or any(v == 0 for v in held.values())
        look(t)
        return out, after
    def listened(t, changes, wake):
        out, after = listen(t, changes, wake)
        low.update(out)
        look(t)
        return out, after
    requester.step, child.step = talked, listened
""")
VERDICT = ('    return (None if answers == expected else "answers differ"), trace, end\n',
           '    if clash:\n        return "both ends at once, first at %d ns" % clash[0], trace, end\n'
           '    return (None if answers == expected else "answers differ"), trace, end\n')
ROOT = ("HERE.parents[1]", f"Path({str(HERE.parents[1])!r})")


def changed(name, *edits):
    text = (HERE / name).read_text()
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name} is not the scored version")
        text = text.replace(old, new)
    return text


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "chip.py").write_text(changed("chip.py", PIN))
        (Path(tmp) / "bench.py").write_text(changed("bench.py", ROOT, WATCH, VERDICT))
        sys.exit(subprocess.run([sys.executable, "-B", tmp + "/bench.py", *sys.argv[1:]]).returncode)
