"""Extra regressions on the saved sessions created by rehearse.py."""
from pathlib import Path
import sys
import tempfile
import subprocess

from check import read, require
from rehearse import save


def test(target):
    with tempfile.TemporaryDirectory() as tmp:
        def expect(name, raw, code):
            path = Path(tmp) / f'{name}.sr'
            save(path, raw)
            run = subprocess.run([sys.executable, 'check.py', name, path],
                                 capture_output=True, text=True)
            print(name, run.stdout.strip())
            require(run.returncode == code and run.stdout.startswith(('PASS', 'FAIL')[code]),
                    run.stderr or 'unexpected status')

        usb = read(target / 'usb.sr')
        eop = usb.rindex(bytes(32), 0, usb.rindex(bytes(32))) + 32
        sop = usb.index(b'\x01', eop)
        for gap in (31, 32, 104, 105):
            expect('usb', usb[:eop] + b'\x02'*gap + usb[sop:], int(gap not in (32, 104)))
        expect('usb', usb[:sop], 1)
        both = read(target / 'dual.sr')
        # Either missing transmitter, or the same bytes sent too late.
        expect('dual', bytes(x | 16 for x in both), 1)
        expect('dual', bytes(x & 16 | 4 for x in both), 1)
        late = bytes(x & 15 | (both[max(i-600, 0)] & 16) for i, x in enumerate(both))
        expect('dual', late, 1)
        expect('uart', read(target / 'uart.sr')[:-6500], 1)


if __name__ == '__main__':
    test(Path(sys.argv[1]))
