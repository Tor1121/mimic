# SPDX-License-Identifier: Apache-2.0
"""Verify the three sampled bytes on every clock, without the PIO simulator."""

from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path
import json
import zlib

ROOT = Path(__file__).resolve().parent.parent
CAPTURE = ROOT / 'alarm/captures.json'


def samples(record, raw):
    fair, layers = record['fair'], record['layers']
    assert len(raw) == 3 * record['n'] == 7500 and record['setup'] == 408
    assert sha256(raw).hexdigest() == record['sha256']
    pins, out, status = raw[0::3], raw[1::3], raw[2::3]
    # GPIO0 on and off transitions. The warning selector changes before
    # the second rising edge. The two synchronizer clocks are visible.
    rising = [t for t in range(1, len(pins)) if (pins[t] & ~pins[t-1]) & 1]
    falling = [t for t in range(1, len(pins)) if (~pins[t] & pins[t-1]) & 1]
    assert rising == [42, 1287] and falling == [657, 1993]
    assert all(b & 0xe0 == (32 if t >= 1200 else 0) for t, b in enumerate(pins))
    assert all((b >> 1) & 15 == 1 + (5*t) % 14 for t, b in enumerate(pins))

    # Derive the pre-edge PAGE_LOAD mask. SM0 and SM1 first request on
    # clock 2. A worker reissues after a high and a low output clock.
    # SM3 requests four clocks after each rising input. It can re-arm
    # four clocks after each falling input if the warning has started.
    ask = {2: 3, rising[0]+4: 8}
    if fair:
        ask.update({rising[1]+4: 8, falling[0]+4: 8, falling[1]+4: 8})
    busy = 0
    active, done, next_pulse = None, None, None
    enabled = False
    start = None
    code = 0
    running = []
    for t, (s, y) in enumerate(zip(status, out)):
        assert s == busy, ('page', t, s, busy)
        pulse = 3 if t == 0 else 0
        if next_pulse is not None:
            owner = next_pulse
            next_pulse = None
            if owner == 3:
                running.append(t)
                if pins[t-2] & 1:
                    start = t
                    code = 5 if pins[t-2] & 32 else 10
                    enabled = True
            else:
                pulse = 1 << owner
                ask[t+2] = ask.get(t+2, 0) | pulse
        busy |= ask.get(t, 0)
        # Complete and dispatch on the same edge. The next pre-edge
        # read already sees the released machine's bit low.
        if t == done:
            next_pulse = active
            busy &= ~(1 << active)
            active = None
        if active is None and busy:
            offset = next_pulse + 1 if fair and next_pulse is not None else 0
            order = [(offset+i) % 4 for i in range(4)]
            active = next(sm for sm in order if busy & (1 << sm))
            done = t+99
        output = (pins[t-2] >> 1) & 15 if t >= 2 else 0
        if enabled:
            # WAIT sees a falling GPIO0 two clocks later. OUT relinquishes
            # ownership on the following edge while side-set clears GPIO14.
            if not pins[t-3] & 1:
                enabled = False
                if not layers:
                    output = 0
            elif layers or t-start in (0, 3):
                output = 15 if t-start < 3 else code
        assert y == (enabled << 6) | (pulse << 4) | output, ('pins', t, y)
    assert running == ([300, 795, 1488, 2181] if fair else [])


def decode(recording):
    identity = json.loads((ROOT / 'identity.json').read_bytes())['variants']
    assert recording['hz'] == 48_000_000 and len(recording['samples']) == 4
    for name in ('c2', 'd2'):
        assert recording['variants'][name] == dict(src=identity[name]['src'], cases=4, chips=8, clocks=23264)
    tables, tapes = {}, {}
    for item in recording['samples']:
        assert type(item['fair']) is bool and type(item['layers']) is bool
        key = str(int(item['fair'])) + str(int(item['layers']))
        assert key not in tables
        raw = zlib.decompress(b64decode(item['tape'], validate=True))
        samples(item, raw)
        signature = item['sha256']
        tables[key] = signature
        tapes[signature] = b64encode(raw).decode('ascii')
    assert tables['00'] == tables['01'] and len(tapes) == 3
    return dict(variants=recording['variants'], hz=recording['hz'], n=2500, setup=408,
                keys='fair,layers', series=tables, bytes='input,output,page_load',
                encoding='base64, three bytes per clock', tapes=tapes)
