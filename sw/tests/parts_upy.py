"""Run under MicroPython by test_parts.py: a parts test against a recording
of the same test under CPython. Every register access and every pause must
be the one that was recorded, and the printout the same, so what the model
showed about the script holds for the interpreter on the Pico too."""
import json
import sys

sw = sys.argv[2]
for place in (sw, sw + "/board", sys.argv[3]):
    sys.path.insert(0, place)

import parts_lib
import parts_tests
import witness
from mimic.host import Host

with open(sys.argv[1]) as f:
    record = json.load(f)
events, at = record["events"], [0]


def take(kind, *what):
    event = events[at[0]]
    at[0] += 1
    if event[0] != kind or event[1:1 + len(what)] != list(what):
        raise SystemExit("event %d: the recording has %s, MicroPython did %s %s" % (at[0] - 1, event, kind, what))
    return event[-1]


class Bus:
    def read(self, addr):
        return take("r", addr)

    def write(self, addr, data):
        take("w", addr, data)

    def idle(self, clocks):
        pass                    # the recording holds accesses and pauses, not idle bus clocks


parts_lib.now_us = lambda: take("t")
parts_lib.now_ms = lambda: parts_lib.now_us() // 1000
parts_lib.sleep_ms = lambda ms: take("s", ms)
parts_lib.since = lambda new, old: new - old
parts_tests.CLOCK_MS = record["clock_ms"]
witness.files = lambda *a: None
options = record["options"]
if "adc" in options:
    readings = options["adc"]
    options["adc"] = lambda count, period: readings.pop(0)
if "second" in options:
    value = options["second"]
    options["second"] = lambda rom: value
    options["search"] = lambda: True
lines = []
ok = parts_tests.run(record["name"], host=Host(Bus()), log=lines.append, clk_hz=record["clk_hz"], **options)
print("\n".join(lines))
if at[0] != len(events):
    raise SystemExit("stopped after %d of %d events" % (at[0], len(events)))
print("MicroPython: %d events identical" % at[0])
