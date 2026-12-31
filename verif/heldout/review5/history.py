"""Run from any directory in this checkout. Supply the external work path."""
import json
from pathlib import Path
import re
import subprocess
import sys

H = Path(__file__).resolve().parent.parent
ROOT = H.parents[1]
BASE = '2e17f740fb854a58653172cb1c84a499c2916902'
TIP = 'cead8f6bb80344785020f25c9199155a7eeada99'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def check_path(commit, path):
    path = 'verif/heldout/' + path
    assert git('rev-parse', commit + ':' + path) == git('rev-parse', TIP + ':' + path)
    print(path, 'unchanged since', commit)


for chain in ('2e17f74 ae51a4a 0fa78e0 d049782 4868076 5fe9cdd 040ded3 5446bc2 62a8633 fcd9aed 6470c20 cead8f6',
              '5446bc2 b28cdea 2f947ab fcd9aed'):
    commits = chain.split()
    for a, b in zip(commits, commits[1:]):
        git('merge-base', '--is-ancestor', a, b)
    print('Verified ancestry', chain)

for commit, paths in [('d049782', 'BRIEF5.md descriptions5 records5.tsv review5.tsv pads5.py score5.py round5.py'),
                      ('4868076', 'runs5'), ('5fe9cdd', 'map5.json'),
                      ('040ded3', 'results5.jsonl'),
                      ('5446bc2', 'second5/RULES.md second5/pads5_second.py'),
                      ('62a8633', 'judge5.py second5/judge5_second.py'), ('6470c20', 'second5/results5_second.jsonl')]:
    for path in paths.split():
        check_path(commit, path)
for result in ('judge5.py', 'map5.json', 'results5.jsonl', 'second5/RULES.md',
               'second5/judge5_second.py', 'second5/results5_second.jsonl'):
    print(result, 'added', git('log', '--diff-filter=A', '--format=%H', TIP, '--', 'verif/heldout/' + result))
for folder in ['src', 'sw/mimic']:
    assert git('rev-parse', BASE + ':' + folder) == git('rev-parse', TIP + ':' + folder)
    print(folder, 'diff', git('diff', '--name-status', BASE, TIP, '--', folder) or 'none')
    print(folder, 'tree', git('rev-parse', TIP + ':' + folder))

runs = H / 'runs5'
lines = (runs / 'deliveries.sha256').read_text().splitlines()
names = (Path(sys.argv[1]) / 'first.names').read_text().splitlines()
assert len(lines) == len(names) == 31
assert len(set(line[:64] for line in lines)) == 31
for line, name in zip(lines, names, strict=True):
    assert re.fullmatch('[a-f0-9]{64}  ' + re.escape(name + '.zip'), line)
    assert (runs / name / 'driver.py').is_file()
    assert not (runs / (name + '.zip')).exists()
print('31 distinct SHA-256 entries match directory names. No original ZIPs to hash.')
# Compare the old and revised report readers against all frozen declarations.
sys.path.insert(0, str(H))
import judge5
old = {'__file__': judge5.__file__}
exec(git('show', '5fe9cdd:verif/heldout/judge5.py'), old)
print('Changed parsed declarations by device and seed count')
for line in (H / 'results5.jsonl').read_text().splitlines():
    row = json.loads(line)
    name = row['name']
    report = (runs / name / 'REPORT.md').read_text()
    field = next(r.split('\t')[5] for r in (H / 'review5.tsv').read_text().splitlines()
                 if r.split('\t')[1] == name)
    seeds = [r['case'] for r in row['send']]
    changed = 0
    for case in row['send']:
        before = old['intended'](old['declared'](report), field, case['case'])
        after = judge5.intended(judge5.declared(report), field, seeds, case['case'])
        assert after == case['expected']
        if before != after:
            assert before is None
            changed += 1
    if changed:
        print(name, changed, 'missing -> declared')
