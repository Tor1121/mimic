"""Create good and waveform-damaged .sr files, then run the public checker."""
import concurrent.futures
import itertools
import json
import os
import random
import subprocess
import sys
from pathlib import Path

import bench
import check
from unittest.mock import patch
from vectors import CASES, ROOT
import programs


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
        mask = 16 if name == 'uart' else CASES[name][1]
        bit = next(b for b in range(8) if mask >> b & 1 and check.edges(raw, b))
        pos = check.edges(raw, bit)[0] + 3
        damaged = raw[:pos] + bytes(x ^ (1 << bit) for x in raw[pos:pos+3]) + raw[pos+3:]
    if name == 'usb':
        raw, damaged = (bytes(x << 2 for x in buf) for buf in (raw, damaged))
    for suffix, content, expected in [('', raw, 0), ('-bad', damaged, 1)]:
        path = target / (name + suffix + '.sr')
        save(path, content)
        run = subprocess.run([sys.executable, Path(__file__).with_name('check.py'), name, path], text=True, capture_output=True)
        print(name, phase, run.stdout.strip(), flush=True)
        if run.returncode != expected or not run.stdout.startswith(('PASS', 'FAIL')[expected]):
            raise RuntimeError(name + suffix + run.stderr)


def pico_line(byte):
    # Run the same four instruction words on the independent RP2040 emulator.
    case = dict(sm=0, prog=programs.uart_tx.instructions, stream=[byte], preload=1,
                pads0=0, pad_sched=[], max_instr=20, execctrl=(1 << 30) | (3 << 12),
                shiftctrl=1 << 19, pinctrl=(2 << 29) | (1 << 20) | (2 << 10) | 2)
    Path('pico.json').write_text(json.dumps([case]))
    out = subprocess.check_output(['node', ROOT.parent / 'oracle/run_pio.js',
                                   'pico.json'], text=True)
    trace = json.loads(out)[0]['trace']
    check.require(len(trace) == 18, 'unexpected Pico instruction count')
    line = bytearray()
    pc = 0
    for state in trace:
        cycles = 1 + ((case['prog'][pc] >> 8) & 7)
        line.extend([(state[11] >> 2) & 1] * (10 * cycles))
        pc = state[0]
    return line


def capture(lib, name):
    if name in ('usb', 'uart'):
        return getattr(bench, name)(lib)
    _, _, us, pulls = CASES[name]
    chip = bench.Chip(lib, pulls)
    # Use the Pico filesystem and loader, replacing only the hardware interfaces.
    import january
    sent = []
    from types import SimpleNamespace
    with patch.object(january, 'reference', return_value=SimpleNamespace(put=sent.append)):
        go = january.load(name)
        chip.trace.clear()
        go()
    chip.advance(us * 40 + 1000)
    if name == 'dual':
        byte, = sent
        line = pico_line(byte)
        start = len(chip.trace) - us * 40
        for i in range(len(chip.trace)):
            level = line[i-start] if start <= i < start + len(line) else 1
            chip.trace[i] = chip.trace[i] & ~64 | (level << 6)
    return bytes(chip.trace)


def run_case(job):
    lib, target, name, phase = job
    data = capture(lib, name)
    if name in CASES:
        ref = json.loads(Path(__file__).with_name('edges.json').read_text())[name]
        check.require(reference(data, CASES[name][1]) == ref, name + ' changed RTL trace')
    trial(name, data, target, phase)


if __name__ == '__main__':
    lib, target = map(lambda s: Path(s).resolve(), sys.argv[1:3])
    target.mkdir(exist_ok=True)
    from stage import stage
    stage(target / 'pico')
    os.chdir(target / 'pico')
    sys.path.insert(0, str(Path.cwd()))
    bench.gates(lib)
    rng = random.Random(193)
    def job(name):
        return lib, target, name, rng.randrange(24000)
    run_case(job('uart'))
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        list(pool.map(run_case, [job(name) for name in CASES if name != 'dual']))
    run_case(job('usb'))
    run_case(job('dual'))
