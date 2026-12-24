# SPDX-License-Identifier: Apache-2.0
"""Partition every source phase for two USB DATA0 packets at 48 MHz."""
import argparse
from collections import Counter
from hashlib import sha256
from json import dumps
from pathlib import Path
from subprocess import PIPE, run

from bench import _response
from challenge import RECORD, stage, traffic

SCALE = 1_000_000


def partitions(levels, ppm):
    # With denominator d = 1e6 + ppm, input symbol i starts at
    # floor((4*i*1e6 + phase) / d) after the sampled first K. Only
    # actual transitions matter. Returning to idle after J is no edge.
    d = SCALE + ppm
    cuts = {0, d}
    for i in range(1, len(levels)):
        if levels[i-1] != levels[i]:
            cuts.add((-4 * i * SCALE) % d)
    cuts = sorted(cuts)
    return zip(cuts, cuts[1:])


def sweep(simulator, quick=False):
    setup = stage("DATA0", repeat=True)
    rows = []
    clocks = 0
    digest = sha256()
    for report in (bytes(8), bytes([255] * 8)):
        data = _response(report, "DATA0", None)
        for ppm in (-2500, -2000, 2000, 2500):
            boundaries = list(partitions(data, ppm))
            gaps, verdicts, rejected = Counter(), Counter(), []
            tested, denied = 0, 0
            if quick:
                boundaries = [boundaries[0], boundaries[-1]]
            for lo, hi in boundaries:
                # One vector for each equivalence class. To show that
                # no possible transition is omitted, its last integer
                # phase must produce the same input as its first.
                def vector(phase, expect):
                    return traffic(data, expect, ppm=ppm, phase=phase, repeat=True, duration=4608)

                predicted = vector(lo, report)
                assert predicted == vector(hi-1, report)
                tested += hi - lo
                for label, stream in (("accepted", predicted), ("silent", vector(lo, None))):
                    trace = setup + stream
                    result = run([simulator], input=trace, stdout=PIPE)
                    if not result.returncode:
                        n = len(trace) // RECORD.size
                        assert result.stdout == f"{n} clocks identical\n".encode()
                        clocks += n
                        digest.update(trace)
                        verdicts[label] += 1
                        break
                    assert result.returncode == 1
                else:
                    raise AssertionError((report.hex(), ppm, lo, hi, result.stdout))
                if label == "accepted":
                    nominal = 4 * (len(data) - 1)
                    actual = (nominal * SCALE + lo) // (SCALE + ppm)
                    gap = nominal + 17 - actual
                    assert 8 <= gap <= 30
                    gaps[gap] += 1
                else:
                    denied += hi - lo
                    if rejected and rejected[-1][1] == lo:
                        rejected[-1][1] = hi
                    else:
                        rejected.append([lo, hi])
            if not quick:
                assert tested == SCALE + ppm
            rows.append(dict(report=report.hex(), symbols=len(data), ppm=ppm,
                             denominator=SCALE + ppm, tested=tested, denied=denied,
                             rejected=rejected, counts=verdicts, ack_gap=gaps))
    print(dumps(dict(clocks=clocks, quick=quick, observations=rows, trace=digest.hexdigest(),
                     simulator=sha256(Path(simulator).read_bytes()).hexdigest()), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("--quick", action="store_true", help="only the first and last phase bins")
    sweep(**vars(parser.parse_args()))
