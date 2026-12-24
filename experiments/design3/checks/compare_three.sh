#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Feed one original recording to three simulators, with two independent
# verdicts from the existing sealed-input comparator at each level.
set -euo pipefail
checks=$(realpath "$(dirname "$0")")
previous=$(realpath "$checks/../../design2")
alpha=$(realpath "${1:?two-feature reference}")
second=$(realpath "${2:?first trial}")
third=$(realpath "${3:?second trial}")
out=$(realpath -m "${4:?new directory}")
scope="${5:?device, common or heldout}"
prefix="${6:-}"
mkdir "$out"
export REPLAY_SIM="$out/replay-both"
export FROZEN_SIM="$alpha/verif/replay/obj_dir/Vreplay_top"
export SECOND_SIM="$second/verif/replay/obj_dir/Vreplay_top"
export THIRD_SIM="$third/verif/replay/obj_dir/Vreplay_top"
export CANDIDATE_SIM="$out/other-two"
cc -std=c11 -O2 -Wall -Wextra -Werror "$previous/combined/replay_both.c" -o "$REPLAY_SIM"
cat > "$CANDIDATE_SIM" <<'INNER'
#!/bin/sh
set -eu
export FROZEN_SIM="$SECOND_SIM" CANDIDATE_SIM="$THIRD_SIM"
exec "$REPLAY_SIM"
INNER
chmod u+x "$CANDIDATE_SIM"
for tree in "$alpha" "$second" "$third"; do
    git -C "$tree" diff --quiet
    git -C "$tree" write-tree >>"$out/trees"
    git -C "$tree" write-tree --prefix=src/ >>"$out/sources"
done
# Inputs are the original tests and model. Register defaults are also
# compared for every input and state in prove_off.py.
python3 -B - "$out" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

p = Path(sys.argv[1])
paths = [Path(os.environ[k]) for k in ("FROZEN_SIM", "SECOND_SIM", "THIRD_SIM")]
assert all(f.is_file() and os.access(f, os.X_OK) for f in paths)
assert all(not f.samefile(g) for i,f in enumerate(paths) for g in paths[:i])
hashes = [hashlib.sha256(f.read_bytes()).hexdigest() for f in paths]
assert len(set(hashes)) == 3
table = {tree: dict(source=src, executable_sha256=sha)
         for tree, src, sha in zip((p/"trees").read_text().splitlines(),
                                    (p/"sources").read_text().splitlines(), hashes, strict=True)}
assert len(table) == 3 and len({r["source"] for r in table.values()}) == 3
(p/"replays.json").write_text(json.dumps(table, indent=2)+"\n")
def run(buffer, **overrides):
    return subprocess.run([os.environ["REPLAY_SIM"]], input=buffer, capture_output=True,
                          env=dict(os.environ, **overrides))
# Look for the expected output on an idle cycle after reset. A truncated
# record and an early-success executable at each leaf have to fail.
import struct
edge = struct.pack("<HHBBIHBxxx", 0, 0, 1, 0, 0, 0, 0)
ok = run(edge)
assert ok.returncode == 0 and ok.stdout == b"1 clocks identical\n", ok
assert run(edge[:-1]).returncode != 0
for leaf in ("FROZEN_SIM", "SECOND_SIM", "THIRD_SIM"):
    result = run(edge, **{leaf: "/bin/true"})
    assert result.returncode != 0, (leaf, result)
print("Three distinct simulators, one sealed recording, four negative controls OK", flush=True)
PY
bash "$checks/replay.sh" "$alpha" "$out/$scope" "$scope" "$prefix"
