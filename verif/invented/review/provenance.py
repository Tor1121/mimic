"""Usage: python -B provenance.py /path/to/delivered"""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from sys import argv
from zipfile import ZipFile

root = Path(__file__).resolve().parents[3]
where = 'verif/invented/'
fixed = 'f778c22d2366d3c9b4caec0343f9a95b318f58b0'
base = '2c383b95d8bb319ccb6d1d2023baf60ec0f28909'
added = 'da7b5ac62f73450fdf8143b5679c0a673ba4d34d'
writers = 'f4e61edb44ec9807b6034c5ddb88caeef49ee88e'

def git(*args):
    return check_output(['git',*args],cwd=root)

def read(rev, path):
    return git('show',rev+':'+where+path)

def utc(value):
    return datetime.fromtimestamp(int(value), timezone.utc).isoformat()

for a,b in [(writers,fixed),(fixed,base),(base,added)]:
    git('merge-base','--is-ancestor',a,b)
for line in git('log','-5','--format=%H %at %ct',added).decode().splitlines()[::-1]:
    rev, author, commit = line.split()
    print(rev,utc(author),utc(commit))
    if rev == fixed:
        assert max(utc(author),utc(commit)) < '2026-12-30T14:30:00+00:00'
assert b'ROUND = 35279212 ' in read(fixed,'invented.py')
assert b'ROUND = None ' in read(fixed+'^','invented.py')
for path in ['src','sw/mimic','verif/replay'] + [where+p for p in
        ('bench.py','chip.py','play.py','pulse.py','BRIEF.md','test_bench.py','test_invented.py','practice','rehearsal')]:
    assert not git('diff',writers,base,'--',path)
    print('identical',path)
print(git('diff',writers,base,'--',where+'invented.py').decode().replace('\n \n','\n\n').rstrip())
activity=(Path(__file__).parent/'pushes.tsv').read_text().splitlines()
before=added
for row in activity[:5]:
    event,stamp,ref,action,parent,head=row.split('\t')
    assert head==before and ref=='refs/heads/invented/deliveries' and action=='push'
    before=parent
    if head==fixed:
        assert stamp<'2026-12-30T14:30:00Z'
        print('GitHub recorded push',event,head,stamp)
assert activity[4].endswith(fixed)
assert read(fixed,'invented.py') == read(base,'invented.py')
for file in sorted((root/where/'sealed').glob('*.zip')):
    h=sha256(file.read_bytes()).hexdigest()
    assert h.encode() in read(writers,'invented.py')
    print(file.name,h)
manifest = read(fixed,'deliveries.tsv')
assert manifest == read(base,'deliveries.tsv') == read(added,'deliveries.tsv')
assert not git('diff',base,added,'--',where+'programs')
rows = [line.split('\t') for line in manifest.decode().splitlines()]
assert len(rows)==40 and {int(n) for n,_,_ in rows} == set(range(1,27)) | set(range(41,55))
print('ID\tarchive SHA256 matched\tcandidate SHA256\tidentical members')
for n,_,h in rows:
    file = Path(argv[1])/(n+'.zip')
    assert file.read_bytes() == read(added,'delivered/'+file.name)
    assert sha256(file.read_bytes()).hexdigest()==h, n
    folder = 'programs/'+n+'/'
    with ZipFile(file) as z:
        assert sorted(z.namelist())==sorted(git('ls-tree','--name-only',base+':'+where+folder[:-1]).decode().splitlines()), n
        for name in z.namelist():
            assert z.read(name)==read(base,folder+name)==(root/where/folder/name).read_bytes(), (n,name)
        print(n,h,sha256(z.read('candidate.py')).hexdigest(),','.join(z.namelist()),sep='\t')
