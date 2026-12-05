#!/usr/bin/env python3
"""Plant faults in the USB device driver, one at a time, and see whether the
tests notice. Run from sw/:  python3 tests/plant_usb_faults.py

A fault the tests do not notice is either a hole in the tests or a change no
host can see; the two known ones of the second kind are marked. Exit code 0
when every other fault makes a test fail. The driver file is restored
afterwards."""
import pathlib
import subprocess
import sys

DRIVER = pathlib.Path(__file__).resolve().parent.parent / "mimic" / "drivers" / "usb_device.py"
TESTS = "enumerates or address_is_changed or ends_early"

FAULTS = [   # (what, text in the driver, what it becomes, a host can see it)
    ("the rest of a word is left in the OSR", "        if 0 < self._osr_count() < 32:", "        if False:", True),
    ("sent() does not look at the OSR", "self.host.tx_empty(self.IN) and self._osr_count() != 0", "self.host.tx_empty(self.IN)", True),
    ("the address changes before the status stage is over",
     'self._tx, self._then = [("DATA1", b"")], lambda: dev.set_address(value & 0x7F)',
     'self._tx = [("DATA1", b"")]; dev.set_address(value & 0x7F)', True),
    ("no empty packet after a full last one", "if not parts or (len(data) < length and len(parts[-1]) == self.packet):", "if not parts:", True),
    ("an empty packet after every full last one (dropped at the next SETUP)",
     "(len(data) < length and len(parts[-1]) == self.packet)", "len(parts[-1]) == self.packet", False),
    ("a bus reset is ignored", "        if dev.reset_seen():", "        if False:", True),
    ("the data stage starts with DATA0", '("DATA0" if i % 2 else "DATA1", part)', '("DATA1" if i % 2 else "DATA0", part)', True),
    ("the machines run while the address is replaced", "        self.host.set_enabled(both, False)\n", "        pass\n", True),
    ("no jump to the start after the new address", "            self._exec(sm, isa.encode(isa.OP_JMP, 0, 0))", "            pass", True),
    ("a queued packet is kept at a SETUP", "self._tx, self._then, self._stale = [], None, True\n            if (kind",
     "self._tx, self._then, self._stale = [], None, False\n            if (kind", True),
    ("a queued packet is kept at a reset (dropped at the next SETUP)",
     "            self._stale = not dev.cancel()\n            if dev.addr", "            if dev.addr", False),
    ("a queued packet is kept at an early status stage",
     "            self._tx, self._then, self._stale = [], None, True\n        if self._stale:", "            pass\n        if self._stale:", True),
    ("cancel() leaves the first word in the OSR",
     "            if self._osr_count() < 32:\n                self._exec(self.IN, isa.encode(isa.OP_OUT, (3 << 5) | 0, 0))        # out null, 32\n        self.host.set_enabled(on)",
     "        self.host.set_enabled(on)", True),
]


def main():
    keep = DRIVER.read_text()
    bad = 0
    try:
        for what, old, new, visible in FAULTS:
            assert keep.count(old) == 1, "the driver has changed: " + what
            DRIVER.write_text(keep.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "tests/test_usb_device.py", "-k", TESTS],
                               cwd=DRIVER.parent.parent.parent, capture_output=True, text=True, timeout=600)
            caught = r.returncode != 0
            ok = caught == visible
            bad += not ok
            print("%-8s %-10s %s" % ("caught" if caught else "passes", "" if ok else "UNEXPECTED", what), flush=True)
    finally:
        DRIVER.write_text(keep)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
