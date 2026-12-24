# SPDX-License-Identifier: Apache-2.0
"""Operate on disposable vector arcs and raw log fragments."""
from gzip import compress
from hashlib import sha256
import json

import pytest

from probe import MASTER, NOTICE, original, outside, values
from review import notices, report


def arcs():
    lines = ['(TIMESCALE 1ns)', f'(CELLTYPE "{MASTER}")']
    for i in range(16):
        lines.append(f"    (IOPATH A_CLK A_DOUT[{i}] (1.50{i%10}:2:3.422) (1.701:2:3.116))")
    return ("\n".join(lines) + "\n )\n").encode()


@pytest.mark.parametrize("corner,edge,bound,step", [
    ("fast", (1500, 1701), 1500, 10), ("slow", (3422, 3116), 3430, -10)
])
def test_edges(corner, edge, bound, step):
    data = original(arcs(), corner)
    assert values(data, corner) == (edge, bound)
    assert outside(data, corner, bound)
    assert not outside(data, corner, bound+step)


@pytest.mark.parametrize("old,new", [
    (b"A_DOUT[4]", b"A_DOUT[1]"), (b"A_DOUT[9]", b"A_DOUT"),
    (b"1ns", b"1ps"), (b"3.422", b"3.4221"), (b"1.701:2:", b"1.701::")
])
def test_bad_arc(old, new):
    with pytest.raises(ValueError):
        original(arcs().replace(old, new), "slow")


@pytest.mark.parametrize("message", [
    NOTICE[:-1], NOTICE[1:], NOTICE+b"x", b"other\n"+NOTICE, b"sorry: unknown\n"
])
def test_stderr(message):
    with pytest.raises(ValueError):
        notices(b"ok\n"+message, message)


@pytest.mark.parametrize("count", [0, 1, 100])
def test_log(count):
    err = count * NOTICE
    assert notices(b"normal\n"+err, err) == count
    with pytest.raises(ValueError):
        notices(b"normal\n"+NOTICE+err, err)
    with pytest.raises(ValueError):
        notices(b"normal\n"+err, err+NOTICE)


@pytest.mark.parametrize("compressed", [False, True])
def test_receipt(tmp_path, compressed):
    sdf = tmp_path/"delays"
    raw = arcs()
    sdf.write_bytes(compress(raw) if compressed else raw)
    log = b"run\n\n"+NOTICE*2
    paths = b"ram A_CLK A_DOUT 3420 3120\n"
    (tmp_path/"run.log").write_bytes(log)
    (tmp_path/"stderr.log").write_bytes(NOTICE*2)
    (tmp_path/"paths.txt").write_bytes(paths)
    obj = dict(log_sha256=sha256(log).hexdigest(), paths_sha256=sha256(paths).hexdigest(),
               sdf_sha256=sha256(raw).hexdigest(), corner="slow")
    result = tmp_path/"result.json"
    result.write_text(json.dumps(obj))
    got = report(tmp_path, sdf)
    assert got["vector_notices"] == 2
    assert got["possible_min_difference_ps"] == -302
    assert got["possible_max_difference_ps"] == 304
    for bad in (b"", paths*2, paths.replace(b"3420", b"3430"), paths.replace(b"3120", b"3119")):
        (tmp_path/"paths.txt").write_bytes(bad)
        result.write_text(json.dumps(dict(obj, paths_sha256=sha256(bad).hexdigest())))
        with pytest.raises(ValueError):
            report(tmp_path, sdf)
    result.write_text(json.dumps(obj))
    with pytest.raises(ValueError, match="Changed paths"):
        report(tmp_path, sdf)
