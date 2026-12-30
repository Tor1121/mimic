"""Probe the one-to-two field translation using actual unmapped driver output."""
import json
from pathlib import Path
import sys

work = Path(sys.argv[1]).resolve()
held = Path(__file__).resolve().parent.parent
name = 'regency_fan'
base = work / 'first'
sys.path[:0] = [str(base / 'sw'), str(base / 'verif/heldout/runs5' / name), str(held)]
import driver
import pads5
from mimic.sim import Sim

row, = (r for r in map(json.loads, (held / 'results5.jsonl').read_text().splitlines()) if r['name'] == name)


def expand(event):
    translated = event.copy()
    field, = translated.keys() - {'model', 'channel', 'mic'}
    translated['command'] = field
    translated['value'] = translated.pop(field)
    return translated


for case in row['send']:
    decoded = [{k: v for k, v in event.items() if k != 'protocol'} for event in case['program']['judge']]
    assert case['expected'] != decoded and list(map(expand, case['expected'])) == decoded
print('Send, original keys 0/3, split 3/3')

files = [s.split('\t') for s in (held / 'records5.tsv').read_text().splitlines() if s.startswith(name + '\t')]
for case, (_, file, digest, _, _) in zip(row['receive'], files, strict=True):
    assert case['case'] == digest[:12]
    levels = bytes(pads5.receive(work / 'judge/build/src/rtl_433', work / 'judge/rtl_433_tests' / file, driver.RX_HZ))
    for wrong in (False, True):
        stream = iter(())
        sim = Sim(pads=lambda: next(stream, 0))
        driver.arm(sim, wrong=wrong)
        stream = iter(levels)
        raw = driver.receive(sim, len(levels))
        normalized = list(map(expand, raw))
        assert normalized == case['control' if wrong else 'program']['readings']
        assert raw != case['published'] and (normalized == case['published']) != wrong
print('Receive, original keys 0/3, split 3/3. Controls 0/3 both ways on receive.')
