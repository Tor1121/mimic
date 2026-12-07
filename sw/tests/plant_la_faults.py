#!/usr/bin/env python3
"""Plant faults in the logic analyser's driver, one at a time, and see
whether its tests notice. Run from sw/:
python3 tests/plant_la_faults.py

Exit code 0 when every fault makes a test fail. The file is restored
afterwards."""
import pathlib
import subprocess
import sys

SW = pathlib.Path(__file__).resolve().parent.parent
DRIVER = SW / "mimic" / "drivers" / "logic_analyser.py"

FAULTS = [   # (what, text in the driver, what it becomes)
    ("the ISR shifts left", "set_in_shift(True, True, self.bits)", "set_in_shift(False, True, self.bits)"),
    ("a word is not moved down before it is cut up", ">> (32 - self.bits)", ""),
    ("the sampling machine's FIFOs are not joined", 'c.set_fifo_join("rx")', 'c.set_fifo_join("none")'),
    ("the relays' links are off", "c.set_tx_link(True)", "c.set_tx_link(False)"),
    ("the trigger's level is the other one for edges",
     'level = 1 if trigger in ("high", "rising")', 'level = 1 if trigger in ("high", "falling")'),
    ("an edge trigger waits for the same level twice", "isa.encode_wait(1 - level,", "isa.encode_wait(level,"),
    ("the sampling machine is not stopped before reading",
     "        h.set_enabled(1 << self.sm, False)\n        out = []", "        out = []"),
    ("the divider is ignored", "set_clkdiv(self.div)", "set_clkdiv(1)"),
    ("the first pin is ignored", "set_in_pins(self.first_pin)", "set_in_pins(0)"),
    ("a word a clock into relays is allowed", "div * self.per_word < 2", "div * self.per_word < 1"),
    ("done() looks at machine 0 always", "R.FDEBUG_RXSTALL_LSB + self.sm", "R.FDEBUG_RXSTALL_LSB"),
    ("the VCD names pins from 0", "p = (first_pin + k) & 31", "p = k"),
    ("a relay without autopull", "c.set_out_shift(True, True, 32)", "c.set_out_shift(True, False, 32)"),
    ("the samples of a word in the wrong order",
     "(w >> (k * self.pins)) & mask", "(w >> ((self.per_word - 1 - k) * self.pins)) & mask"),
    ("the host reads one machine too early", "self.last = sm + relays", "self.last = sm + max(relays - 1, 0)"),
    ("the program wraps to its start, trigger and all", "wrap_target=loop, wrap=loop", "wrap_target=0, wrap=loop"),
    ("autopush at 32 bits whatever the sample width",
     "set_in_shift(True, True, self.bits)", "set_in_shift(True, True, 32)"),
    ("the VCD writes every pin at every change", "if before is None or ((s ^ before) >> k) & 1:", "if True:"),
    ("triggered() looks for address 0", "== self._loop", "== 0"),
    ("stop() leaves the machines running",
     "without reading.\"\"\"\n        self.host.set_enabled(", "without reading.\"\"\"\n        (lambda *a: None)("),
]


def main():
    keep = DRIVER.read_text()
    missed = 0
    try:
        for what, old, new in FAULTS:
            assert keep.count(old) == 1, "the driver has changed: " + what
            DRIVER.write_text(keep.replace(old, new))
            try:
                caught = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "tests/test_logic_analyser.py"],
                                        cwd=SW, capture_output=True, text=True, timeout=600).returncode != 0
            except subprocess.TimeoutExpired:
                caught = True
            missed += not caught
            print("%-8s %s" % ("caught" if caught else "MISSED", what), flush=True)
    finally:
        DRIVER.write_text(keep)
    print("%d of %d caught" % (len(FAULTS) - missed, len(FAULTS)))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
