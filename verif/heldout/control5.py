"""Excluded Oregon recordings only. Exercise both adapters without a chip."""
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import pads5
import pool5


def check(work):
    devices = pool5.catalogue(work)
    name = devices[pool5.CONTROL][0]
    repo = work / "rtl_433_tests"
    pool5.clean(repo, pool5.TESTS)
    if name != "oregon_scientific_sl109h" or not any(
            r[1] == name and r[-1].startswith("prior:") for r in pool5.rows(pool5.HERE / "inventory5.tsv")):
        raise ValueError("expected excluded Oregon control")
    records = [r for r in pool5.rows(pool5.HERE / "records5.tsv") if r[0] == name]
    if len(records) != 3:
        raise ValueError("expected three excluded recordings")
    for _, filename, digest, answer, answer_hash in records:
        for path, wanted in [(filename, digest), (answer, answer_hash)]:
            if sha256((repo / path).read_bytes()).hexdigest() != wanted:
                raise ValueError(f"hash mismatch: {path}")
        expected = pool5.messages((repo / answer).read_bytes())
        trace = bytes(pads5.receive(work / "build/src/rtl_433", repo / filename, 1_000_000))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.ook"
            for rate in (1_000_000, 10_000_000):
                # Wrong clock deliberately shortens all durations tenfold.
                pads5.send(path, trace, bytes([1]) * len(trace), rate)
                events = pool5.judge(work, "-R", str(pool5.CONTROL), "-F", "json",
                                     "-M", "protocol", "-s", "1000000", "-r", path)
                match = pool5.identify(events, expected) == pool5.CONTROL
                if match != (rate == 1_000_000):
                    raise ValueError(f"unexpected comparison: {filename} at {rate}")
        print(filename, "matched, wrong clock rejected")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
