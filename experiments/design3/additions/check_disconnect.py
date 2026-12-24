# SPDX-License-Identifier: Apache-2.0
"""Read the archived evidence without compiling the chip or running a model."""
import json
from hashlib import sha256
from pathlib import Path

import pytest

import disconnect as d


def digest(data):
    return sha256(data).hexdigest()


def test_sources():
    record = json.loads((d.HERE / "after.json").read_bytes())
    assert (record["circuit"], record["reference"], record["clock_ns"]) == ("e1", d.BASE, 25)
    source = (d.HERE.parent / "bridge/e1-spi.json").read_bytes()
    files = json.loads(source)["compiled_sha256"]
    assert record["source"] == digest(json.dumps(files, sort_keys=True).encode())
    assert record["driver"] == digest(Path(d.__file__).read_bytes())
    assert record["monitor"] == digest((d.HERE / "disconnect.cpp").read_bytes())


@pytest.mark.parametrize("name", ["ethernet", "i2c"])
def test_quiet_clocks(name):
    record = json.loads((d.HERE / "after.json").read_bytes())["examples"][name]
    samples, cut, transactions = d.expand(name)
    assert (record["trace_sha256"], record["clocks"]) == d.TRACES[name]
    assert record["expanded_sha256"] == digest(samples)
    assert record["transactions"] == transactions == record["writes"] + record["reads"]
    assert record["last_access"] < cut == record["cutoff"]
    quiet = samples[cut*d.SIZE:]
    assert len(quiet) == d.SIZE * record["quiet_clocks"]
    assert set(quiet[0::d.SIZE]) == set(quiet[1::d.SIZE]) == {1}
    assert set(quiet[2::d.SIZE]) == {0}
    assert sum(quiet[8::d.SIZE]) == record["sda_low"]
    assert quiet[12::d.SIZE].count(3) == record["transmit"]
    assert record["transmit"] + record["sda_low"] > 0
    changes = record["broken_output_rejected"]
    assert changes["miso"] == 8
    signal = "mimic_low" if name == "i2c" else "td_p"
    step = changes[signal]
    assert step >= cut
    assert samples[step*d.SIZE + d.HEADER.index(signal)-1] == 1
