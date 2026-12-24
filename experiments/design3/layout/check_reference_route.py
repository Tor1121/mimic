# SPDX-License-Identifier: Apache-2.0
"""Read a timed-out dev4 control separately from E1 measurements."""
from hashlib import sha256
import gzip
from pathlib import Path

from routing import iterations


def test_main_ordinary_stopped_early():
    raw=gzip.decompress((Path(__file__).parent/"routing/main-46-ndr-none-drt.log.gz").read_bytes())
    assert sha256(raw).hexdigest()=="6b8b892370647b772bdb9949b2a93b99dd0bcebe03e14bacfe8a57cf391988dd"
    assert raw.endswith(b"gave up after 335 minutes\n")
    sequence,=iterations.read(raw.decode())
    assert iterations.totals(sequence)==dict(completed=53,cpu=47517,elapsed=14750,last=5,open_iteration=53)
    assert sequence[-2]["layers"]=={"Metal2":1,"Metal4":4}
    assert sequence[-2]["categories"]=={"Short":5}
    assert sequence[-1]["mode"]=="stubborn tiles" and "count" not in sequence[-1]
    slow=[r for r in sequence[:-1] if r["mode"]=="stubborn tiles"]
    assert len(slow)==7 and sum(r["elapsed"] for r in slow)==7260
    assert b"elapsed time = 01:17:06," in raw.split(b"Start 53rd")[-1]


def test_main_capped_stops():
    for name,expected,n,cpu,elapsed,count in [
        ("iters5","6bc5d3ea0c56ef5f5aea09a2c9fdb2c363fa0b4f0c6d9d153b8b4a3f721377bc",46,50192,16265,55),
        ("iters10","e56b52f8812e40ac0463937fcb0cac84b802b198b30cae7b3725ac29c8e12b30",43,42990,12692,16)
    ]:
        raw=gzip.decompress((Path(__file__).parent/f"routing/main-46-{name}-drt.log.gz").read_bytes())
        assert sha256(raw).hexdigest()==expected
        assert raw.endswith(b"gave up after 335 minutes\n")
        sequence,=iterations.read(raw.decode())
        assert iterations.totals(sequence)==dict(completed=n,cpu=cpu,elapsed=elapsed,last=count,open_iteration=n)
        assert sequence[-1]["mode"]=="stubborn tiles" and "count" not in sequence[-1]
    assert b"Completing 90% with 12 violations." in raw.split(b"Start 43rd")[-1]
    assert sequence[-2]["layers"]=={"Metal2":16}
