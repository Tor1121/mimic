# SPDX-License-Identifier: Apache-2.0
"""Count vector delay notices separately from the original SDF warning audit."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import re

from probe import NOTICE, original, require, values


def notices(log, stderr):
    n = stderr.count(NOTICE)
    require(stderr == n*NOTICE, "Unrecognized simulator error stream")
    require(log.endswith(b"\n"+stderr), "Different merged simulator error stream")
    stdout = log[:len(log)-len(stderr)-1]
    require(b"sorry:" not in stdout.lower() and NOTICE.splitlines()[1] not in stdout,
            "Unexpected diagnostic on standard output")
    return n


def report(folder, sdf):
    result = json.loads((folder/"result.json").read_bytes())
    log, paths, stderr = [(folder/name).read_bytes()
                          for name in ("run.log", "paths.txt", "stderr.log")]
    raw = sdf.read_bytes()
    if raw.startswith(b"\x1f\x8b"):
        raw = decompress(raw)
    for name, data in (("log", log), ("paths", paths), ("sdf", raw)):
        require(sha256(data).hexdigest() == result[name+"_sha256"], "Changed "+name)
    n = notices(log, stderr)
    corner = result["corner"]
    arcs = original(raw, corner)
    pair, bound = values(arcs, corner)
    line = re.findall(rb"^\S+ A_CLK A_DOUT (\d+) (\d+)$", paths, re.M)
    require(len(line) == 1, "Missing or duplicated SRAM readback")
    observed = tuple(map(int, line[0]))
    require(all(v % 10 == 0 and abs(v-p) <= 5 for v, p in zip(observed, pair)),
            "Unexpected SRAM readback")
    # When bit 0 selects the direction, any other changing bit may disagree.
    # Bit 0 itself can move in only one direction from each known old value.
    differences = [actual - arc for bit, edges in arcs.items()
                   for direction, arc in enumerate(edges)
                   for actual in (observed if bit else [observed[direction]])]
    return dict(corner=corner, sdf_sha256=result["sdf_sha256"],
                log_sha256=result["log_sha256"], stderr_sha256=sha256(stderr).hexdigest(),
                vector_notices=n, input_ps=pair, readback_ps=observed, outer_ps=bound,
                possible_min_difference_ps=min(differences),
                possible_max_difference_ps=max(differences))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("sdf", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.output, args.sdf), sort_keys=True, indent=2))
