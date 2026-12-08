"""Run under MicroPython by test_board.py: a board script (the self-test,
or the one named as third argument, with the keyword arguments given as
JSON in a fourth) against a recording of the SPI traffic
it produced on the reference model. Every byte the library sends must be
the byte it sent under CPython."""
import json
import sys

sw = sys.argv[2]
sys.path.insert(0, sw)
sys.path.insert(0, sw + "/board")

from mimic.host import Host
from mimic.spi import SpiBus
script = __import__(sys.argv[3] if len(sys.argv) > 3 else "selftest")

with open(sys.argv[1]) as f:
    log = json.load(f)
pos = [0]


def xfer(tx):
    want, answer = log[pos[0]]
    pos[0] += 1
    got = "".join("%02x" % b for b in tx)
    if got != want:
        raise AssertionError("transaction %d: sent %s, CPython sent %s" % (pos[0] - 1, got, want))
    return bytes(int(answer[i:i + 2], 16) for i in range(0, len(answer), 2))


lines = []
how = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}          # keyword arguments for the script
ok = script.run(Host(SpiBus(xfer)), lines.append, **how)
print("\n".join(lines))
if not ok or pos[0] != len(log):
    raise SystemExit("the script failed, or stopped after %d of %d transactions" % (pos[0], len(log)))
print("MicroPython replay: %d transactions identical" % pos[0])
