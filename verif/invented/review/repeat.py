"""Run under Python with pytest and Verilator on PATH. Argument = original ZIP directory."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile, copytree
from subprocess import run
import sys


here = Path(__file__).resolve().parent
source = here.parent
root = source.parents[1]
first = '612cb4446113dd803fc65f5592b8637763b83440'
seed = sha256(first.encode()).digest()
ids = [f'{n:02}' for group in (range(1,11), range(11,27), range(41,55))
       for n in sorted(group, key=lambda n: sha256(seed + f'{n:02}'.encode()).digest())[:4]]
print(seed.hex(), *ids, flush=True)
workspace = TemporaryDirectory(dir=here, prefix='.work-')
scratch = Path(workspace.name) / 'score'
bench = scratch / 'verif/invented'
for part in ('src', 'sw/mimic', 'verif/replay'):
    copytree(root / part, scratch / part, ignore=lambda *_: ['obj_dir','__pycache__'])
bench.mkdir()
for name in ['bench.py','chip.py','invented.py','drand.json','deliveries.tsv']:
    copyfile(source / name, bench / name)
packages = Path(sys.argv[1]).resolve(strict=True)
run(['make','-C',scratch / 'verif/replay'], check=True)
expected = {r[:2]:r for r in (source / 'results.tsv').read_text().splitlines()}
def verify(n):
    path = bench / 'results.tsv'
    run([sys.executable, 'invented.py', 'score', 'drand.json',
         source/'sealed/hidden-v3.zip', source/'sealed/hidden-hard2.zip', packages, n],
        cwd=bench, check=True)
    row, = [r for r in path.read_text().splitlines() if r[:2]==n]
    return row
with ThreadPoolExecutor(4) as pool:
    rows = list(pool.map(verify,ids))
(here/'repeat.tsv').write_text(''.join(r+'\n' for r in rows))
assert rows == [expected[n] for n in ids]
workspace.cleanup()
print('All rows match')
