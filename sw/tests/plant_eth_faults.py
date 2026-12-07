#!/usr/bin/env python3
"""Plant faults in the Ethernet receiving program, in the driver for both
directions and in the model's Manchester decoder, one at a time, and see
whether the tests notice. Run from sw/:
python3 tests/plant_eth_faults.py [number of the first fault to plant, from 0]

Exit code 0 when every fault makes a test fail. The files are restored
afterwards.

Three things in the driver are not in the list because nothing a test can
do shows them: the check that a frame is a whole number of bytes (such a
frame has a wrong CRC as well); the second look at the queue before machine
3 leaves it (it matters only to a host with no delay at all between two
register accesses, and even the model's bus has enough); and a watchdog of
2**2 ticks in place of 2**3 (it would do, with less to spare)."""
import pathlib
import subprocess
import sys

SW = pathlib.Path(__file__).resolve().parent.parent
PROGRAM = SW / "examples" / "ethernet_rx.pio"
DRIVER = SW / "mimic" / "drivers" / "ethernet.py"
MODEL = SW / "mimic" / "model.py"
TESTS = ["tests/test_ethernet_rx.py", "tests/test_eth_ping.py"]

FAULTS = [   # (what, file, text, what it becomes)
    # the program
    ("the CRC unit is not switched on for a frame", PROGRAM,
     "    set pins, 1         ; CRC unit on, from its start value\n", "    nop\n"),
    ("the CRC unit is left on after a frame", PROGRAM,
     "    set pins, 0         ; CRC unit off: the transmitter may want it\n", "    nop\n"),
    ("the host's request flag is not lowered", PROGRAM, "    irq clear 5 ", "    nop         "),
    ("the request flag is lowered before the machine is ready for a frame", PROGRAM,
     "    set x, 26           ; the longest frame the queue holds: 26 words,\n", "    irq clear 5\n    set x, 26\n"),
    ("the machine takes a word more than the queue holds", PROGRAM, "    set x, 26 ", "    set x, 27 "),
    ("what is left of the last word is not pushed", PROGRAM,
     "    push                ; what is left of its last word\n", "    nop\n"),
    ("the rest of a frame that is too long is not let go by", PROGRAM,
     "    jmp pin drop        ; longer than the queue: let the rest go by\n", "    nop\n"),
    ("the machine does not wait for the start of a frame", PROGRAM,
     "    jmp pin go          ; pin 27: the start of a frame has gone by\n    jmp idle\n", "    nop\n    nop\n"),
    # the driver
    # (2**2 ticks would still do, with less to spare: a bit is due every four clocks, give or take one)
    ("the watchdog ends a frame after two ticks without a bit", DRIVER,
     'c.set_watchdog(rx.public["end"], 3)', 'c.set_watchdog(rx.public["end"], 1)'),
    ("poll() does not look at the request flag", DRIVER,
     "(bus.read(R.IRQ) >> self.NEXT) & 1 \\\n                or ", ""),
    ("a frame with a wrong CRC is given as good", DRIVER,
     "bool(good and n % 8 == 0", "bool(n % 8 == 0"),
    ("machine 3 stays on the queue after it has sent", DRIVER,
     "        bus.write(R.sm_reg(3, R.SM_EXTCTRL), self._tx_cfg.extctrl)\n        return frame\n", "        return frame\n"),
    ("send() does not stop the listening", DRIVER, "        self.stop_listening()\n", ""),
    ("stop_listening() leaves the queue as it is", DRIVER,
     "        for sm in (0, 1, 2):\n            host.sm_clear_fifos(sm)\n            host.sm_restart(1 << sm)\n", ""),
    ("stop_listening() leaves the CRC unit on", DRIVER,
     "        host.sm_exec(0, isa.encode_set(isa.SET_PINS, 0))                 # CRC unit off\n", ""),
    ("machine 3 ticks every clock: 20 Mbit/s", DRIVER,
     'set_fifo_join("tx").set_clkdiv_int_frac(2)', 'set_fifo_join("tx").set_clkdiv_int_frac(1)'),
    ("sent() does not wait for machine 3 to be back at its start", DRIVER,
     " or bus.read(R.sm_reg(3, R.SM_ADDR)) != 0)", ")"),
    # the decoder (the model's; the Verilog is held to it by lockstep)
    ("an edge one sample early is not taken for the edge of the bit", MODEL,
     "take = edge and not seen and q in (7, 0, 1, 2)", "take = edge and not seen and q in (0, 1, 2)"),
    ("an edge one sample late is not taken for the edge of the bit", MODEL,
     "take = edge and not seen and q in (7, 0, 1, 2)", "take = edge and not seen and q in (7, 0, 1)"),
    ("the receiver does not follow the sender's clock", MODEL,
     'moved = None if not take else "late" if q == 2 else "early" if q == 7 else None', "moved = None"),
    ("two alternating bits are preamble enough", MODEL, "elif x and alt >= 6:", "elif x and alt >= 2:"),
    ("a frame may start with 0 0 as well as 1 1", MODEL, "elif x and alt >= 6:", "elif alt >= 6:"),
    ("a bit left over from one frame is given as the first of the next", MODEL,
     'if any(e.mrx_take for e in effects) or got == "start":', "if any(e.mrx_take for e in effects):"),
    ("the receiver stays on without its setting", MODEL,
     "        if not mrx_on:\n            st, self.mrx_valid = (st[0], MRX_IDLE) + st[2:], 0\n", ""),
    ("a coded IN that waits for a bit does not count for the watchdog", MODEL,
     "stall = wait_stall = dropped = True\n                    e.coded = \"rx wait\"", "stall = dropped = True\n                    e.coded = \"rx wait\""),
]


def main():
    missed = []
    for what, path, old, new in FAULTS[int(sys.argv[1]) if len(sys.argv) > 1 else 0:]:
        text = path.read_text()
        assert text.count(old) == 1, (what, text.count(old))
        path.write_text(text.replace(old, new))
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"] + TESTS,
                               cwd=SW, capture_output=True, text=True, timeout=600)
            caught = r.returncode != 0
            tail = [ln for ln in r.stdout.splitlines() if ln.startswith("FAILED") or ln.startswith("ERROR")]
        except subprocess.TimeoutExpired:
            caught, tail = True, ["FAILED the tests never finish: a driver waits for ever"]
        finally:
            path.write_text(text)
        print("%-7s %s%s" % ("caught" if caught else "MISSED", what, ("   [" + tail[0][7:90] + "]") if tail else ""), flush=True)
        if not caught:
            missed.append(what)
    print("%d faults, %d caught" % (len(FAULTS), len(FAULTS) - len(missed)))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
