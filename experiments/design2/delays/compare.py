"""Compare every port with the RTL at both clock edges, from reset release."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

HALF = 10417
PERIOD = 2 * HALF
MISO = 4  # character for bit 3 in the string starting at uo_out[7]


def events(folder):
    with (folder / "ports.log").open() as stream:
        yield from stream


def records(folder, tally):
    cases = ET.parse(folder / "results.xml").findall(".//testcase")
    assert len(cases) == 1 and not list(cases[0])
    assert (cases[0].get("classname"), cases[0].get("name")) == ("timed_pins", "change_bus")
    rises, samples, unknown, strobes = 0, 0, 0, 0
    released = False
    output = "x" * 24
    sck = "0"
    last_change = None
    last_sample = None
    digest = hashlib.sha256()
    sequence = hashlib.sha256()
    delays = Counter()
    for line in events(folder):
        kind, stamp, value, *other = line.split()
        t = int(stamp)
        if kind == "o":
            assert len(value) == 24
            if value[MISO] != output[MISO]:
                last_change = t
            if released:
                for index, (a, b) in enumerate(zip(output, value)):
                    if a != b:
                        delays[(t - HALF) % PERIOD] += 1
                        if a not in "01" or b not in "01":
                            assert index == MISO
                            unknown += 1
            output = value
            continue
        if kind == "h":
            if not t:
                assert value == "000000001"
                continue
            assert (HALF - t) % PERIOD == 5000
            assert value[0] == "1"
            if not released:
                assert t == 17 * HALF - 5000 and output == "0" * 24
                released = True
            if sck == "0" and value[-2] == "1":
                assert value[-1] == "0" and output[MISO] in "01"
                gap = t - last_change
                assert gap > 0
                last_sample = gap if last_sample is None else min(gap, last_sample)
                strobes += 1
            sck = value[-2]
        elif kind in ("r", "f"):
            if kind == "r":
                assert t == (2 * rises + 1) * HALF
                rises += 1
            else:
                assert t == 2 * rises * HALF
            if not released:
                continue
            assert t == (17 + samples) * HALF
            samples += 1
            assert other == [output]
            assert set(value) <= set("01")
            if set(output) - set("01"):
                assert set(output[:MISO] + output[MISO + 1:]) <= set("01")
            digest.update(line.encode())
        else:
            raise ValueError("Unexpected record " + kind)
        sequence.update(line.encode())
        yield line
    assert strobes > 0 and samples > 100000 and delays
    tally.update(rises=rises, sampled_edges=samples, samples_sha256=digest.hexdigest(),
                 samples_and_host_sha256=sequence.hexdigest(), spi_samples=strobes,
                 min_miso_stable_ps=last_sample, miso_unknown_changes=unknown,
                 output_changes=sum(delays.values()), max_output_delay_ps=max(delays))


def compare(rtl, routed):
    from itertools import zip_longest

    a, b = {}, {}
    for left, right in zip_longest(records(rtl, a), records(routed, b)):
        if left != right:
            raise ValueError(f"First differing record {left!r} versus {right!r}")
    for key in ("rises", "sampled_edges", "samples_sha256", "samples_and_host_sha256", "spi_samples"):
        assert a[key] == b[key]
    return b


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    print(json.dumps(compare(*map(Path, sys.argv[1:])), indent=2))
