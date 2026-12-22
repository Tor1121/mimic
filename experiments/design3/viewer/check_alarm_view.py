# SPDX-License-Identifier: Apache-2.0
"""Damage captures, including re-signed samples, and check that decoding rejects them."""
from base64 import b64encode, b64decode
from hashlib import sha256
import json
import zlib
import pytest
from decode_alarm import CAPTURE, decode


def load():
    return json.loads(CAPTURE.read_bytes())


def test_accepted():
    data = decode(load())
    assert len(data['tapes']) == 3
    assert len(data['series']) == 4
    assert data['series']['00'] == data['series']['01']


@pytest.mark.parametrize("key,t,byte,bit", [
    ('00', 250, 1, 6), ('00', 102, 2, 0), ('01', 47, 2, 3),
    ('10', 303, 1, 2), ('10', 660, 1, 0), ('10', 2000, 1, 7),
    ('11', 1287, 0, 0), ('11', 600, 0, 5), ('11', 40, 0, 2),
    ('11', 300, 1, 6), ('11', 460, 1, 0), ('11', 1293, 2, 1),
    ('11', 795, 2, 3), ('11', 1488, 1, 0), ('11', 1996, 1, 6),
    ('11', 102, 1, 4), ('11', 2181, 1, 4),
])
def test_corrupt(key, t, byte, bit):
    rec = load()
    item, = [r for r in rec['samples'] if (r['fair'], r['layers']) == tuple(map(int, key))]
    raw = bytearray(zlib.decompress(b64decode(item['tape'])))
    raw[3*t+byte] ^= 1 << bit
    item.update(tape=b64encode(zlib.compress(raw)).decode(), sha256=sha256(raw).hexdigest())
    with pytest.raises(AssertionError):
        decode(rec)


@pytest.mark.parametrize("key", ["identity", "duplicate", "short", "hash", "setup", "length"])
def test_malformed(key):
    rec = load()
    if key == 'identity':
        rec['variants']['c2']['src'] = rec['variants']['d2']['src']
    if key == 'duplicate':
        rec['samples'][1] = rec['samples'][0]
    if key == 'short':
        rec['samples'].pop()
    if key == 'hash':
        rec['samples'][2]['sha256'] = '0' * 64
    if key == 'setup':
        rec['samples'][3]['setup'] += 1
    if key == 'length':
        rec['samples'][2]['n'] -= 1
    with pytest.raises(AssertionError):
        decode(rec)
