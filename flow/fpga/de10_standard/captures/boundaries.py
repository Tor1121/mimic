"""Extra regressions on the saved sessions created by rehearse.py."""
from pathlib import Path
import sys
import shutil
import itertools
import json
import tempfile
import subprocess

from check import read, require
from rehearse import save


def test(target):
    with tempfile.TemporaryDirectory() as tmp:
        serial = itertools.count()

        def expect(name, raw, code):
            path = Path(tmp) / f'{name}-{next(serial)}.sr'
            save(path, bytes(x << 2 for x in raw) if name == 'usb' else raw)
            run = subprocess.run([sys.executable, 'check.py', name, path],
                                 capture_output=True, text=True)
            print(name, run.stdout.strip())
            require(run.returncode == code and run.stdout.startswith(('PASS', 'FAIL')[code]),
                    run.stderr or 'unexpected status')

        usb = bytes(x >> 2 for x in read(target / 'usb.sr'))
        eop = usb.rindex(bytes(32), 0, usb.rindex(bytes(32))) + 32
        sop = usb.index(b'\x01', eop)
        for gap in (31, 32, 104, 105):
            expect('usb', usb[:eop] + b'\x02'*gap + usb[sop:], int(gap not in (32, 104)))
        expect('usb', usb[:sop], 1)
        both = read(target / 'dual.sr')
        expect('dual', bytes(x | 64 for x in both), 1)
        # Either missing transmitter, or the same bytes sent too late.
        expect('dual', bytes(x | 16 for x in both), 1)
        expect('dual', bytes(x & 80 | 4 for x in both), 1)
        late = bytes(x & ~16 | (both[max(i-600, 0)] & 16) for i, x in enumerate(both))
        expect('dual', late, 1)
        expect('uart', read(target / 'uart.sr')[:-6500], 1)


def evidence(target):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def report(status):
            run = subprocess.run([sys.executable, 'check.py', 'all', root],
                                 capture_output=True, text=True)
            require(run.returncode == status, run.stdout + run.stderr)
            return run.stdout

        names = ['uart', 'usb', *json.loads(Path('edges.json').read_text())]
        require(report(1).count('OPEN') == 12, 'missing rows')
        for name in names:
            shutil.copy(target / (name + '.sr'), root)
        require(report(0).count('PASS') == 12, 'incomplete good session')
        shutil.copy(target / 'uart-bad.sr', root / 'uart-2.sr')
        require('FAIL uart-2.sr' in report(1), 'lost retry')
        with (root / 'dual.sr').open('ab') as out:
            out.write(b'changed')
        require('file changed since first check' in report(1), 'missed changed raw file')
        print('PASS report, retries and file integrity')


if __name__ == '__main__':
    test(Path(sys.argv[1]))
    evidence(Path(sys.argv[1]))
