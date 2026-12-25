"""Create good and waveform-damaged .sr files, then run the public checker."""
import concurrent.futures
import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

import bench
import check
from vectors import CASES, writes


def reference(data, mask):
    channels = {str(b): check.edges(data[:-1000], b) for b in range(8) if mask >> b & 1}
    first = min(t[0] for t in channels.values() if t)
    for bit, times in channels.items():
        widths = [b-a for a, b in zip([first]+times, times)]
        channels[bit] = [[len(list(group)), w] for w, group in itertools.groupby(widths)]
    return [mask, data[0] & mask, channels]


def save(path, data):
    subprocess.run(['sigrok-cli', '-I', 'binary:numchannels=8:samplerate=24000000',
                    '-i', '-', '-o', str(path)], input=data, check=True)


def sample(data, mhz, phase):
    # Exact integer phase in 1/24000 of an analyser sample, zero-order hold.
    return bytes(data[(i*24000+phase)*mhz//576000] for i in range(len(data)*24//mhz))


def trial(name, data, target, phase):
    raw = sample(data, 24 if name in ('usb', 'uart') else 40, phase)
    if name == 'usb':
        # Stretch the J interval before the device ACK past 6.5 bits.
        where = raw.rindex(bytes(32))  # final EOP
        ack = raw.rindex(b'\x00'*20, 0, where) + 20
        while raw[ack] == 2:
            ack += 1
        damaged = raw[:ack] + b'\x02'*64 + raw[ack:]
    else:
        mask = 1 if name == 'uart' else CASES[name][1]
        bit = next(b for b in range(8) if mask >> b & 1 and check.edges(raw, b))
        pos = check.edges(raw, bit)[0] + 3
        damaged = raw[:pos] + bytes(x ^ (1 << bit) for x in raw[pos:pos+3]) + raw[pos+3:]
    for suffix, content, expected in [('', raw, 0), ('-bad', damaged, 1)]:
        path = target / (name + suffix + '.sr')
        save(path, content)
        run = subprocess.run([sys.executable, 'check.py', name, path], text=True, capture_output=True)
        print(name, phase, run.stdout.strip(), flush=True)
        if run.returncode != expected or not run.stdout.startswith(('PASS', 'FAIL')[expected]):
            raise RuntimeError(name + suffix + run.stderr)


def capture(lib, name):
    if name in ('usb', 'uart'):
        return getattr(bench, name)(lib)
    _, _, us, pulls = CASES[name]
    chip = bench.Chip(lib, pulls)
    rows = writes(name)
    for addr, value in rows[:-1]:
        chip.host.bus.write(addr, value)
    chip.trace.clear()
    chip.host.bus.write(*rows[-1])
    chip.advance(us * 40 + 1000)
    return bytes(chip.trace)


def run_case(job):
    lib, target, name, phase = job
    data = capture(lib, name)
    if name in CASES:
        ref = json.loads(Path('edges.json').read_text())[name]
        check.require(reference(data, CASES[name][1]) == ref, name + ' changed RTL trace')
    trial(name, data, target, phase)


if __name__ == '__main__':
    lib, target = map(lambda s: Path(s).resolve(), sys.argv[1:3])
    target.mkdir(exist_ok=True)
    bench.gates(lib)
    rng = random.Random(193)
    def job(name):
        return lib, target, name, rng.randrange(24000)
    run_case(job('uart'))
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        list(pool.map(run_case, [job(name) for name in CASES if name != 'dual']))
    run_case(job('usb'))
    run_case(job('dual'))
