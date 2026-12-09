#!/usr/bin/env python3
"""Plant faults in the USB panel (the driver, the request hook of the USB
driver, the computer's program, the board's descriptor), one at a time, and
see whether sw/tests/test_usb_panel.py notices. Run from sw/:
python3 tests/plant_panel_faults.py

Each fault is planted in a copy of sw/ in a temporary directory, so nothing
here can be left broken. Exit code 0 when every fault makes a test fail."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

SW = pathlib.Path(__file__).resolve().parent.parent

FAULTS = [
 ("mimic/drivers/usb_panel.py", "lights=(9, 12, 13, 14, 15)", "lights=(8, 12, 13, 14, 15)"),
 ("mimic/drivers/usb_panel.py", "switches=(11, 12, 13, 14, 15)", "switches=(11, 12, 13, 15, 14)"),
 ("mimic/drivers/usb_panel.py", "(was & ~mask) | on)", "was | on)"),
 ("mimic/drivers/usb_panel.py", "(was & ~mask) | on)", "on)"),
 ("mimic/drivers/usb_panel.py", "self.lights = value & ((1 << len(self.light_pads)) - 1)", "self.lights = value & 0xFF"),
 ("mimic/drivers/usb_panel.py", "answer = bytes([self.switches(), self.lights])", "answer = bytes([self.lights, self.switches()])"),
 ("mimic/drivers/usb_panel.py", "if (kind, request) == (0x40, self.WRITE):", "if request == self.WRITE:"),
 ("mimic/drivers/usb_panel.py", "if (kind, request) == (0xC0, self.READ):", "if kind & 0x80 and request == self.READ:"),
 ("mimic/drivers/usb_panel.py", "if kind == 0xC0 and index == 4:", "if index == 4:"),
 ("mimic/drivers/usb_panel.py", "if kind in (0xC0, 0xC1) and index == 5:", "if kind == 0xC0 and index == 5:"),
 ("mimic/drivers/usb_panel.py", "if request != self.code:", "if False:"),
 ("mimic/drivers/usb_panel.py", 'utf16(guid + "\\0\\0")', 'utf16(guid + "\\0")'),
 ("mimic/drivers/usb_panel.py", 'struct.pack("<IH", 7, len(name))', 'struct.pack("<IH", 1, len(name))'),
 ("mimic/drivers/usb_panel.py", "bytes([code, 0])", "bytes([0, code])"),
 ("mimic/drivers/usb_panel.py", "            if answer is not None:\n                return answer", "            return answer"),
 ("mimic/drivers/usb_device.py", "and (kind & 0x80 or not length):", "and True:"),
 ("mimic/drivers/usb_device.py", "                elif kind & 0x80:\n                    self._tx = self._answer(answer, length)", "                elif kind & 0x80:\n                    self._tx = self._answer(answer, len(answer))"),
 ("mimic/drivers/usb_device.py", "                if answer is None:\n                    dev.stall()", "                if answer is None:\n                    pass"),
 ("mimic/drivers/usb_device.py", "            if kind & 0x60:\n                if answer is None:", "            if kind & 0x40:\n                if answer is None:"),
 ("pc/usb_panel.py", "self.transfer(TO_DEVICE, WRITE, value & 0x1F, 0, 0)", "self.transfer(TO_DEVICE, WRITE, 0, value & 0x1F, 0)"),
 ("pc/usb_panel.py", "        if now != was:\n            panel.set_lights(now)", "        if now != was:\n            panel.set_lights(was or 0)"),
 ("pc/usb_panel.py", "return answer[0], answer[1]", "return answer[1], answer[0]"),
 ("pc/usb_panel.py", "        n += 1\n", "        n += 2\n"),
 ("pc/usb_panel.py", 'if what not in ("follow", "read", "set", "count") or (what == "set") != (len(argv) == 2):', 'if what not in ("follow", "read", "set", "count"):'),
 ("board/usb_demo.py", "DEVICE = bytes([18, 1, 0x00, 0x02, 0xFF", "DEVICE = bytes([18, 1, 0x10, 0x01, 0xFF"),
]


def main():
    missed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for f, old, new in FAULTS:
            work = pathlib.Path(tmp) / "sw"
            shutil.rmtree(work, ignore_errors=True)
            shutil.copytree(SW, work, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
            text = (work / f).read_text()
            assert text.count(old) == 1, "%s has changed: %r" % (f, old)
            (work / f).write_text(text.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "tests/test_usb_panel.py", "-p", "no:cacheprovider"],
                               cwd=work, capture_output=True, text=True)
            caught = r.returncode != 0
            missed += not caught
            print("%-7s %s: %s" % ("caught" if caught else "PASSES", f, " ".join(new.split())[:70]), flush=True)
    print("%d faults, %d not noticed" % (len(FAULTS), missed))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
