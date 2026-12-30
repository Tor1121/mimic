"""Rebuild the writer inputs separately from the returned delivery hashes."""
from hashlib import sha256
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

work = Path(sys.argv[1]).resolve()
held = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(held))
import round5

for root in (held.parents[1], work / 'first', work / 'second'):
    round5.verify_chip(root)
names = round5.tasks()
assert names == (work / 'first.names').read_text().splitlines()
reported = {'esun_en2053': 34, 'martec_mplcd': 31, 'missil_ml0757': 36,
            'springfield': 34, 'tr_502msv': 35}
with TemporaryDirectory(dir=work) as tmp:
    destination = Path(tmp) / 'inputs'
    round5.pack(work / 'judge', destination)
    print('device\tregenerated_brief_sha256\tregenerated_input_zip_sha256\treport_line\treported_input_zip_sha256\tmatch')
    for name in names:
        path = destination / (name + '.zip')
        archive = sha256(path.read_bytes()).hexdigest()
        with ZipFile(path) as zipped:
            brief = sha256(zipped.read('BRIEF5.md')).hexdigest()
        report = (held / 'runs5' / name / 'REPORT.md').read_text()
        line = reported.get(name)
        if line:
            digest, = re.findall('[a-f0-9]{64}', report.splitlines()[line-1])
            print(name, brief, archive, line, digest, archive == digest, sep='\t')
        else:
            print(name, brief, archive, '-', '-', '-', sep='\t')
