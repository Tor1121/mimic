"""Separate setup probe on CPython 3.12. Stop at enable. Never use this for scoring."""
import json
from pathlib import Path
import runpy
import sys
from sys import monitoring as mon

work = Path(sys.argv[1]).resolve()
held = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(work / 'first/sw'))
from mimic.host import Host
from mimic.sim import Sim
from mimic.store import StoreHost


class Enabled(Exception):
    pass


def observe(code, offset):
    args = sys._getframe(1).f_locals
    if code is Host.load_program.__code__:
        key = 'SM' + str(args['sm'])
    elif code is StoreHost.store_page.__code__:
        key = 'page' + str(args['page'])
    elif not args.get("enabled", True):
        return
    else:
        raise Enabled
    assert key not in images
    images[key] = tuple(args['prog'].instructions)


def setup(driver, direction, seed, wrong):
    images.clear()
    try:
        if direction == 'TX':
            driver['send'](seed, wrong=wrong)
        else:
            driver['arm'](Sim(), wrong=wrong)
    except Enabled:
        assert images
        return images.copy()
    raise AssertionError('did not see enable')


images = {}
mon.use_tool_id(0, 'program loads')
mon.register_callback(0, mon.events.PY_START, observe)
for fn in (Host.load_program, StoreHost.store_page, Host.set_enabled, Host.enable_in_sync):
    mon.set_local_events(0, fn.__code__, mon.events.PY_START)
seeds = {r['name']: r['send'][0]['case'] for r in map(json.loads, (held / 'results5.jsonl').open())}
first = {}
print('try\tdevice\tdirection\tHz\twords_by_machine_or_page\tcontrol_changes_zero_based\tcompared_to_first')
for phase in ('first', 'second'):
    for name in (work / (phase + '.names')).read_text().splitlines():
        drv = runpy.run_path(str(work / phase / 'verif/heldout/runs5' / name / 'driver.py'))
        for direction in ('TX', 'RX'):
            normal, control = [setup(drv, direction, seeds[name], wrong) for wrong in (False, True)]
            assert normal.keys() == control.keys()
            differences = [f'{k}[{i}]' for k in normal
                           for i, (a, b) in enumerate(zip(normal[k], control[k], strict=True)) if a != b]
            assert differences, (phase, name, direction)
            key = (name, direction)
            if phase == 'first':
                first[key] = normal
            change = '-' if phase == 'first' else ('same' if first[key] == normal else 'changed')
            sizes = ','.join(f'{k}={len(v)}' for k, v in normal.items())
            print(phase, name, direction, drv[direction + '_HZ'], sizes, ','.join(differences), change, sep='\t')
