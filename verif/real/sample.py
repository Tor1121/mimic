"""Quick check of one physical reply, including FIFO output from Verilog."""

from pathlib import Path
import sys
from fetch import digest
from judge import decode
from play import plan, run
from signals import extract
from score import actual, expected

root = Path(sys.argv[1]).resolve()
row = plan[17]
path = root / "sigrok-dumps" / row["path"]
assert digest(path) == row["sha256"]
config, t, v = extract(path, "am230x")
annotations = []
for line in decode(root, "am230x", config, t, v).decode().splitlines():
    span, value = line.split(": ", 1)
    a, b = map(int, span.split()[0].split("-"))
    annotations.append((a, b, value))
want = [x for _, x in expected("am230x", annotations, config, t[-1])]
assert want == [("02d100eec1", True)]
print("Reference", want)
for retry in (False, True):
    data = run("am230x", config, t, v, second=retry)
    words = [int(line.split()[1]) for line in data.decode().splitlines()[1:]]
    got = actual("am230x", words)
    print("Second" if retry else "First", [hex(x) for x in words], got)
    assert got == (want if retry else [("05a201dd83", False)])
