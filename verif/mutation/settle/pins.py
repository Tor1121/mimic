# SPDX-License-Identifier: Apache-2.0
"""Replay one matching clean and planted package per site. No internal probes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import re
import subprocess
from tempfile import TemporaryDirectory

from sites import HERE, SRC, Path, cases, mutate, require

LATCH = {24, 25, 28, 29, 32, 33, 36, 37, 40, 41, 44, 45}
PROVE = {6, 72, 76, 92, 134, 143, 157, 194, 200, 320, 321, 322, 323}


def frames():
    result = {}
    for line in (HERE / 'frames.txt').read_text().splitlines():
        site, rate, expected, bits = line.split()
        require(rate in '012' and expected in '01' and re.fullmatch('[01]{2,128}', bits)
                and not len(bits) % 2, line)
        result[int(site)] = [f'+rate={rate}', f'+bits={bits}', f'+n={len(bits)}', f'+want={expected}']
    return result


def compile_chip(src, binary, latch):
    args = ['iverilog', '-g2012', '-s', 'pins', '-I', src, '-o', binary]
    if latch:
        lib = Path(os.environ['PDK_CELLS'])
        args += ['-DMIMIC_IHP_CELLS', '-DFUNCTIONAL', lib / 'sg13cmos5l_udp.v',
                 lib / 'sg13cmos5l_stdcell.v']
    subprocess.run([*args, HERE / 'pins.sv', *(src / f for f in mutate.CORE + mutate.SHELL)],
                   check=True, timeout=120)


def run(binary, i, waves, planted):
    cmd = ['vvp', '-n', binary, f'+id={i}', *waves.get(i, [])]
    proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    msg = proc.stdout
    require('ERROR' not in msg, msg)
    if not planted:
        require(proc.returncode == 0 and msg.splitlines()[0] == f'PASS {i}' and 'FATAL' not in msg, msg)
        return 'pass'
    hit = re.findall(rf'^FATAL: .*pins.sv:\d+: DIFF {i} (GPIO12|MISO-[0-9a-f]{{2}}) '
                     r'([0-9a-f]{8}) ([0-9a-f]{8})$', msg, re.M)
    require(proc.returncode == 1 and len(hit) == 1 and hit[0][1] != hit[0][2], msg)
    return '\t'.join(hit[0])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ids', nargs='*', type=int)
    p.add_argument('--jobs', type=int, default=3)
    p.add_argument('--clean-only', action='store_true')
    args = p.parse_args()
    edits = cases()
    waves = frames()
    selected = sorted(args.ids or set(edits) - PROVE)
    require(set(selected) <= set(edits) - PROVE and len(set(selected)) == len(selected), 'wrong IDs')
    with TemporaryDirectory() as work, ThreadPoolExecutor(args.jobs) as pool:
        clean = {k: Path(work) / f'clean-{k}' for k in {i in LATCH for i in selected}}
        for latch, binary in clean.items():
            compile_chip(SRC, binary, latch)

        def check(i):
            try:
                run(clean[i in LATCH], i, waves, False)
                if args.clean_only:
                    return 'clean'
                name, data = edits[i]
                with TemporaryDirectory(dir=work) as tmp:
                    folder = Path(tmp)
                    for f in mutate.CORE + mutate.SHELL + ['mimic_regs.vh']:
                        (folder / f).write_text(data if name == f else (SRC / f).read_text())
                    compile_chip(folder, folder / 'sim', i in LATCH)
                    return run(folder / 'sim', i, waves, True)
            except Exception as error:
                return f'ERROR {error}'

        failed = []
        for i, verdict in zip(selected, pool.map(check, selected)):
            if verdict.startswith('ERROR'):
                failed.append(i)
            print(i, 'latch' if i in LATCH else 'ff', verdict, sep='\t', flush=True)
        require(not failed, f'Unresolved {failed}')


if __name__ == '__main__':
    main()
