"""Check both converters and re-decode the pinned IQ with the actual decoder."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

work = Path(sys.argv[1]).resolve()
held = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(work / 'first/sw'), str(held), str(held / 'second5')]
import pads5
import pads5_second

binary = work / 'judge/build/src/rtl_433'
tests = work / 'judge/rtl_433_tests'
numbers = {r[1]: int(r[0]) for r in (line.split('\t') for line in
           (held / 'review5.tsv').read_text().splitlines()[1:])}
names = (work / 'first.names').read_text().splitlines()


def events(data, number=None):
    rows = [json.loads(s, parse_float=Decimal) for s in data.splitlines() if s.strip()]
    for r in rows:
        r.pop('time', None)
        if number is not None:
            assert r.pop('protocol') == number
    assert rows
    return rows


def validate_edges(path, hz, correct):
    # Check the assumptions dropped in the revised converter, including polarity.
    with TemporaryDirectory() as folder:
        vcd, ook = Path(folder) / 'in.vcd', Path(folder) / 'in.ook'
        subprocess.run([binary, '-c', '0', '-R', '0', '-F', 'null', '-w', vcd, '-w', ook,
                        '-r', path], capture_output=True, check=True)
        rate, = set(map(int, re.findall(r'^;samplerate (\d+) Hz$', ook.read_text(), re.M)))
        data = vcd.read_text()
    assert "$var wire 1 ' AM $end" in data
    unit = (1000000 if rate <= 500000 else 10000000) // rate
    end, extra = divmod(path.stat().st_size, 4 if path.suffix == '.cs16' else 2)
    assert not extra
    positions = []
    for line in data.splitlines():
        if line.startswith('#') and "'" in line and not line.startswith('#0 0/'):
            stamp, *changes = line.split()
            assert [s for s in changes if s.endswith("'")] == [str(1 - len(positions) % 2) + "'"]
            pos, rem = divmod(int(stamp[1:]), unit)
            assert not rem and (not positions or pos >= positions[-1])
            positions.append(pos)
    assert positions and len(positions) % 2 == 0 and positions[-1] <= end
    ticks = [(p * hz + rate // 2) // rate for p in [0, *positions, end]]
    expected = b''.join(bytes([i % 2]) * (b - a) for i, (a, b) in enumerate(zip(ticks, ticks[1:])))
    assert expected == correct
    return Counter('high' if i % 2 else 'low' for i in range(1, len(positions))
                   if ticks[i] == ticks[i+1])


stats = Counter()
for line in (held / 'records5.tsv').read_text().splitlines()[1:]:
    name, file, digest, answer, ahash = line.split('\t')
    if name not in names:
        continue
    path = tests / file
    raw = (tests / answer).read_bytes()
    assert sha256(raw).hexdigest() == ahash and sha256(path.read_bytes()).hexdigest() == digest
    number = numbers[name]
    for mode in ([], ['-R', str(number)]):
        out = subprocess.run([binary, '-c', '0', *mode, '-F', 'json', '-M', 'protocol',
                              '-r', path], capture_output=True, check=True)
        assert events(out.stdout, number) == events(raw), name
    stats['verified pairs'] += 1
    hz = runpy.run_path(str(work / 'first/verif/heldout/runs5' / name / 'driver.py'))['RX_HZ']
    new = pads5_second.receive(binary, path, hz)
    collisions = validate_edges(path, hz, new)
    try:
        original = bytes(pads5.receive(binary, path, hz))
    except ValueError as error:
        assert str(error) == 'invalid or unresolved AM edge' and collisions
        print(name, digest[:12], hz, 'Hz, zero-clock runs', dict(collisions))
        stats['refused'] += 1
    else:
        assert original == new and not collisions
        stats['identical levels'] += 1
print(dict(stats))
