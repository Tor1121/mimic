"""Independently count complete exchanges and verify reruns. No judge imports."""
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
held = here.parent
work = Path(sys.argv[1]).resolve()


def parse(line):
    def unique(items):
        assert len(items) == len(dict(items))
        return dict(items)
    return json.loads(line, parse_float=Decimal, object_pairs_hook=unique)


def exact(x):
    # Compare object keys without order. Keep array order, repetitions and JSON types.
    if isinstance(x, dict):
        return tuple(sorted((k, exact(v)) for k, v in x.items()))
    if isinstance(x, list):
        return [exact(v) for v in x]
    if type(x) in (int, Decimal):
        return Decimal(x)
    return (type(x), x)


def rows(table):
    return [s.split('\t') for s in (held / table).read_text().splitlines()[1:]]


profiles = {r[1]: r for r in rows('review5.tsv') if r[2] == 'pass'}
records = rows('records5.tsv')
mapping = parse((held / 'map5.json').read_text())


def seeds(name):
    lo, hi = map(int, profiles[name][6].split('-'))
    values = []
    i = 0
    while len(values) < 3:
        seed = int(sha256(f'5:{name}:{i}'.encode()).hexdigest(), 16)
        value = lo + seed % (hi - lo + 1)
        if value not in values:
            values.append(value)
        i += 1
    return values


def declared(name, event, phase):
    out = dict(event)
    if phase == 'first':
        for key, new in mapping['rename'].get(name, {}).items():
            if key in out:
                assert new not in out
                out[new] = out.pop(key)
        if name == 'regency_fan':
            key, = out.keys() & set(mapping['split'][name]['fields'])
            assert 'command' not in out and 'value' not in out
            out.update(command=key, value=out.pop(key))
    return dict(out, protocol=int(profiles[name][0]))


def answer(path, digest):
    data = (work / 'judge/rtl_433_tests' / path).read_bytes()
    assert sha256(data).hexdigest() == digest
    result = [parse(s) for s in data.splitlines() if s.strip()]
    for event in result:
        event.pop('time', None)
    assert result
    return result


def recount(record, phase, way):
    name = record['name']
    send = way == 'send'
    key = 'judge' if send else 'readings'
    files = [r for r in records if r[0] == name]
    cases = seeds(name) if send else [r[2][:12] for r in files]
    assert len(set(cases)) == 3 and [r['case'] for r in record[way]] == cases
    good, rejected, errors = 0, 0, 0
    for i, case in enumerate(record[way]):
        if send:
            target = [declared(name, e, phase) for e in case['expected']]
            assert target and all(e[profiles[name][5]] == cases[i] for e in target)
        else:
            target = answer(*files[i][-2:])
            assert exact(target) == exact(case['published'])
        for variant in ('program', 'control'):
            r = case[variant]
            if 'error' in r:
                assert not send and phase == 'first' and 'unresolved AM edge' in r['error']
                assert case['program'] == case['control'] and key not in r
                errors += variant == 'control'
                continue
            assert r['clocks'] > 0 and isinstance(r[key], list)
            equal = exact(r[key]) == exact(target)
            if variant == 'control':
                rejected += not equal
            else:
                good += equal
            assert r['strict'] is equal
    passed = good == rejected == 3 and errors == 0
    assert record[way + '_strict'] is passed
    return passed, good, rejected, errors


def check(phase, source):
    log = {}
    for slot in range(3 if phase == "first" else 2):
        for line in (work / f'{phase}.{slot}.log').read_text().splitlines():
            node, chips, ticks, verdict = line.split('\t')
            name = node.split('[')[1][:-1]
            assert name not in log and verdict == 'identical'
            log[name] = (int(chips), int(ticks))
    results = {}
    for line in (held / source).read_text().splitlines():
        saved = parse(line)
        name = saved['name']
        fresh = parse((work / f'{phase}.{name}.json').read_text())
        assert name not in results and exact(saved) == exact(fresh), name
        counts = [recount(saved, phase, d) for d in ('send', 'receive')]
        clocks = [c[k]['clocks'] for d in ('send', 'receive') for c in fresh[d]
                  for k in ('program', 'control') if 'clocks' in c[k]]
        assert log[name] == (len(clocks), sum(clocks))
        results[name] = [r[0] for r in counts]
        writer.writerow([phase, name, *counts[0], *counts[1], 'equal', *log[name], 'identical'])
    assert set(results) == set(log) == set((work / (phase + '.names')).read_text().split())
    print(phase, len(results), 'equal rows, send/receive', *map(sum, zip(*results.values())),
          'chips/clocks', *map(sum, zip(*log.values())))
    return results


with (here / 'results.tsv').open('w') as output:
    writer = csv.writer(output, delimiter='\t', lineterminator='\n')
    writer.writerow('try device send matches_TX rejected_TX invalid_TX receive matches_RX rejected_RX invalid_RX '
                    'saved_vs_fresh chips clocks replay'.split())
    first = check('first', 'results5.jsonl')
    second = check('second', 'second5/results5_second.jsonl')
assert first.keys() == profiles.keys()
assert second.keys() == {n for n, (_, rx) in first.items() if not rx}
print('latest send/receive', *map(sum, zip(*(first | second).values())))
