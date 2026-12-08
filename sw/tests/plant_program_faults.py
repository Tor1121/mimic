#!/usr/bin/env python3
"""Plant faults in example programs, one at a time, and see whether their
tests notice. Run from sw/:
python3 tests/plant_program_faults.py [name ...]

The faults are made from the program text: every delay one tick shorter
(or one longer where it is none), every number of a SET, OUT or IN one
less, every side-set level the other one, every instruction with a delay
or side-set dropped in turn. Faults that do not assemble are skipped.
Exit code 0 when every fault makes a test fail. The files are restored
afterwards."""
import pathlib
import re
import subprocess
import sys

SW = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SW))
from mimic.asm import assemble  # noqa: E402

# program file -> (test file, -k expression)
PROGRAMS = {
    "wiegand": ("tests/test_more_protocols.py", "wiegand"),
    "ps2_tx": ("tests/test_more_protocols.py", "ps2"),
    "lin": ("tests/test_more_protocols.py", "lin"),
    "modbus": ("tests/test_more_protocols.py", "modbus"),
    "modbus_rx": ("tests/test_modbus.py", "test_"),
    "lin_rx": ("tests/test_lin.py", "test_"),
    "dali_rx": ("tests/test_dali_rx.py", "test_"),
    "hdlc": ("tests/test_hdlc.py", "test_"),
    "rc5": ("tests/test_rc5.py", "test_"),
    "dali": ("tests/test_more_protocols.py", "dali"),
}


# Faults nothing outside the chip can see: (program file, instruction, what
# the fault is). A delay while the line is at rest between two frames only
# makes the rest longer, and a receiver whose tick is a fifth of the
# sender's has that much room in its own timing.
INVISIBLE = {
    ("wiegand", "out y, 32", "a delay"), ("wiegand", "out null, 32", "a delay"),
    ("wiegand", "out null, 32", "out null, 32 -> 31"),          # whatever is left of the word goes either way
    ("wiegand", "jmp pin d0_high", "a delay"), ("wiegand", "in null, 1", "a delay"),
    ("wiegand", "wait 1 pin 0", "a delay"), ("wiegand", "jmp top", "a delay"),
    ("wiegand", "mov osr, pins", "a delay"), ("wiegand", "out null, 1", "a delay"),
    ("wiegand", "out x, 1", "a delay"), ("wiegand", "jmp x-- top", "a delay"),
    ("wiegand", "set x, 1", "a delay"), ("wiegand", "in x, 1", "a delay"), ("wiegand", "wait 1 pin 1", "a delay"),
    ("ps2_tx", "pull block          side 0", "a delay"), ("ps2_tx", "set x, 10           side 0", "a delay"),
    ("modbus", "pull block          side 1", "a delay"), ("modbus", "out y, 32", "a delay"),
    ("modbus", "out y, 32", "out y, 32 -> 31"),                 # the count fits in 31 bits
    ("modbus", "set pins, 0b001", "a delay"), ("modbus", "set pins, 0         side 1", "a delay"),
    ("dali", "set pins, 1", "a delay"), ("dali", "pull block", "a delay"),
    # modbus_rx: a tick more in what is done once the line has been quiet for three bytes
    ("modbus_rx", "jmp !y idle", "a delay"), ("modbus_rx", "mov isr, ~null", "a delay"),
    ("modbus_rx", "jmp pin good", "a delay"), ("modbus_rx", "jmp tell", "a delay"),
    ("modbus_rx", "in null, 2", "a delay"), ("modbus_rx", "push noblock", "a delay"),
    ("modbus_rx", "set pins, 0", "a delay"), ("modbus_rx", "set pins, 0b001", "a delay"),
    ("modbus_rx", "set y, 0", "a delay"),
    ("modbus_rx", "set x, 7            [9]", "delay 9 -> 8"),   # samples a tick earlier: still inside every bit
    ("modbus_rx", "set y, 1", "set y, 1 -> 2"),                 # Y only has to be other than 0
    # lin_rx: a tick more once the line has been quiet for three bytes, or inside a break of thirteen bits
    ("lin_rx", "jmp !y idle", "a delay"), ("lin_rx", "mov isr, ~null", "a delay"),
    ("lin_rx", "push noblock", "a delay"), ("lin_rx", "set y, 0", "a delay"),
    ("lin_rx", "in null, 1", "a delay"), ("lin_rx", "wait 1 pin 0", "a delay"),
    ("lin_rx", "set x, 7            [9]", "delay 9 -> 8"), ("lin_rx", "set y, 1", "set y, 1 -> 2"),
    # dali_rx takes its time from the change in the middle of every bit and looks at the line a quarter
    # of a bit later, four ticks from either end of that half: a tick more or less anywhere is inside
    # what a sender ten percent off needs. And a tick more while the line is at rest changes nothing.
    ("dali_rx", "jmp !y idle", "a delay"), ("dali_rx", "mov isr, ~null", "a delay"),
    ("dali_rx", "push noblock", "a delay"), ("dali_rx", "set y, 0", "a delay"),
    ("dali_rx", "wait 1 pin 0", "a delay"), ("dali_rx", "wait 0 pin 0", "a delay"),
    ("dali_rx", "set y, 1", "a delay"), ("dali_rx", "set y, 1", "set y, 1 -> 2"),
    ("dali_rx", "set x, 15           [10]", "delay 10 -> 9"), ("dali_rx", "jmp pin nought", "a delay"),
    ("dali_rx", "jmp got", "a delay"), ("dali_rx", "in pins, 1          [8]", "delay 8 -> 7"),
    ("dali_rx", "jmp x-- bit", "a delay"),
    ("dali_rx", "jmp pin high_again", "a delay"), ("dali_rx", "jmp low", "a delay"),
    # rc5: the same reasons as for dali_rx in the receiver; in the sender, a tick before a command begins
    ("rc5", "pull block", "a delay"), ("rc5", "set x, 13", "a delay"),
    ("rc5", "jmp !y idle", "a delay"), ("rc5", "mov isr, ~null", "a delay"), ("rc5", "push noblock", "a delay"),
    ("rc5", "jmp pin high_again", "a delay"), ("rc5", "jmp low", "a delay"), ("rc5", "set y, 0", "a delay"),
    ("rc5", "wait 0 pin 0", "a delay"), ("rc5", "wait 1 pin 0", "a delay"),
    ("rc5", "set y, 1", "a delay"), ("rc5", "set y, 1", "set y, 1 -> 2"),
    ("rc5", "set x, 12           [2]", "delay 2 -> 1"), ("rc5", "in pins, 1          [8]", "delay 8 -> 7"),
}


# The same for every instruction of a program. hdlc: the line has a clock
# wire. A tick more in the sender stretches the clock, which the receiver
# follows; a tick more in the receiver is spent before the next edge of a
# clock that is twenty times slower than its own.
INVISIBLE_ANYWHERE = {("hdlc", "a delay")}


def faults(text):
    """(line number, what, new line) for every fault of a program text."""
    out = []
    for n, line in enumerate(text.split("\n")):
        code, _, comment = line.partition(";")
        if not code.strip() or code.strip().startswith(".") or code.strip().endswith(":"):
            continue
        tail = (";" + comment) if comment else ""
        m = re.search(r"\[(\d+)\]", code)
        if m:
            d = int(m.group(1))
            out.append((n, "delay %d -> %d" % (d, d - 1), code[:m.start()] + ("[%d]" % (d - 1) if d > 1 else "") + code[m.end():] + tail))
        else:
            out.append((n, "a delay of 1 added", code.rstrip() + " [1] " + tail))
        m = re.search(r"\b(set|out|in)\s+(\w+)\s*,\s*(0b[01]+|\d+)", code)
        if m:
            v = int(m.group(3), 0)
            if m.group(1) == "set" and m.group(2) in ("pins", "pindirs"):
                new = v ^ 1
            else:
                new = v - 1 if v > 1 else v + 1
            out.append((n, "%s %s, %s -> %d" % (m.group(1), m.group(2), m.group(3), new),
                        code[:m.start(3)] + str(new) + code[m.end(3):] + tail))
        m = re.search(r"\bside\s+([01])\b", code)
        if m:
            out.append((n, "side %s -> %d" % (m.group(1), 1 - int(m.group(1))),
                        code[:m.start(1)] + str(1 - int(m.group(1))) + code[m.end(1):] + tail))
    return out


def main():
    names = sys.argv[1:] or list(PROGRAMS)
    missed = total = 0
    for name in names:
        path = SW / "examples" / (name + ".pio")
        tests, expr = PROGRAMS[name]
        keep = path.read_text()
        # The tests must pass before anything is planted: if one fails
        # already, every fault looks caught.
        if subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", tests, "-k", expr], cwd=SW,
                          capture_output=True).returncode != 0:
            sys.exit("%s: the tests fail on the program as it is; nothing planted" % name)
        try:
            for n, what, new in faults(keep):
                lines = keep.split("\n")
                lines[n] = new
                text = "\n".join(lines)
                try:
                    assemble(text)
                except Exception:
                    continue
                path.write_text(text)
                try:
                    caught = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", tests, "-k", expr], cwd=SW,
                                            capture_output=True, text=True, timeout=600).returncode != 0
                except subprocess.TimeoutExpired:
                    caught = True
                instr = keep.split("\n")[n].split(";")[0].strip()
                unseen = (any(name == f and instr == i and what.startswith(w) for f, i, w in INVISIBLE)
                          or any(name == f and what.startswith(w) for f, w in INVISIBLE_ANYWHERE))
                if unseen and not caught:
                    print("%-9s %s.pio line %d: %s    | %s" % ("invisible", name, n + 1, what, instr), flush=True)
                    continue
                total += 1
                missed += not caught
                print("%-9s %s.pio line %d: %s    | %s" % ("caught" if caught else "MISSED", name, n + 1, what, instr), flush=True)
        finally:
            path.write_text(keep)
    print("%d of %d caught" % (total - missed, total))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
