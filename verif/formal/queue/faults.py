"""Exercise the mutation tool's exact edits on temporary copies."""
import pathlib
import subprocess
import re
import sys
import tempfile

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / 'mutation'))
import mutate


def fifo(src, tmp):
    # Enumerate the first eight generated addresses independently of
    # elaboration. A decrement violates the range on the second visit.
    code = (src / 'mimic_fifo.v').read_text()
    step = re.search(r'for \(w = 0; w (?:<|>=) 2\*DEPTH; w = w ([-+]) 1\)', code)[1]
    if [i * (1 if step == '+' else -1) for i in range(8)] != list(range(8)):
        return 'generate index outside 0..7'
    exe = tmp / 'sim'
    subprocess.run(['iverilog', '-g2012', '-s', 'compare', '-o', exe,
                    here / 'compare.sv', here.parents[1] / 'queue/queue_ref.sv',
                    src / 'mimic_fifo.v'], check=True, capture_output=True, timeout=10)
    p = subprocess.run(['vvp', exe], capture_output=True, text=True, timeout=10)
    if p.returncode == 1 and 'queue mismatch at' in p.stdout:
        return 'list at ' + p.stdout.split('queue mismatch at ')[1].split()[0]
    if p.returncode or 'clean' not in p.stdout:
        raise RuntimeError(p.stdout + p.stderr)
    return 'clean'


def run(name, test, lines=None):
    with tempfile.TemporaryDirectory() as d:
        assert test(mutate.SRC, pathlib.Path(d)) == 'clean'
    for m in mutate.all_candidates([name]):
        if lines and int(m[-1].split(':')[1]) not in lines:
            continue
        with tempfile.TemporaryDirectory() as d:
            try:
                result = test(mutate.planted(m, d), pathlib.Path(d))
            except (subprocess.SubprocessError, RuntimeError) as exc:
                result = 'undecided ' + str(exc)
            print(m[-1], '|', result, flush=True)


if __name__ == '__main__':
    run('mimic_fifo.v', fifo)
    from link import link
    run('mimic_core.v', link, set(range(190, 216)) | set(range(263, 268)))
