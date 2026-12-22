#!/usr/bin/env bash
# Usage: bash live_replay.sh /absolute/trial /absolute/new-directory
set -euo pipefail
ulimit -c 0
a=$(cd "$(dirname "$0")" && pwd)
trial=$(cd "$1" && pwd)
mkdir "$2"
out=$(cd "$2" && pwd)
export PYTHONDONTWRITEBYTECODE=1
export WATCH="$a/watch_reads.sv" WATCH_SIM="$out/Vreplay_top"
python3 -B - "$trial/verif/replay" <<'PY'
from pathlib import Path
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

with TemporaryDirectory() as build:
    subprocess.run(["make", "-C", sys.argv[1], "-f", "Makefile", "-f", "-", "OBJ=" + build],
                   input=b"VFLAGS := $(subst -j 2,-j 1,$(VFLAGS)) $(WATCH)\n", check=True)
    shutil.copy(Path(build) / "Vreplay_top", os.environ["WATCH_SIM"])
PY
export REPLAY_SIM="$out/with-log"
cat > "$REPLAY_SIM" <<'SH'
#!/bin/sh
exec "$WATCH_SIM" "+record=$ACCESS_LOG"
SH
chmod u+x "$REPLAY_SIM"
export PYTHONPATH="$a:$trial/sw:$trial/sw/tests:$trial/verif/replay"

watch_test() (
    export ACCESS_LOG="$out/$1.access" RECEIVE_OUTPUT="$out/$1.bin" REPLAY_LOG="$out/$1.tsv"
    cd "$trial/sw"
    python3 -B -m pytest -q -x -p no:cacheprovider -p recorder "$a/check_live.py::test_$1" > "$out/$1.log" 2>&1
)

# Prove that the monitor is present before counting a pass.
if watch_test old; then
    echo "The original read-ahead error went unnoticed" >&2
    exit 1
fi
grep -F 'early read in frame 1 at 34 with 34 writes' "$out/old.tsv"
watch_test probe
python3 -B - "$out" <<'PY'
from pathlib import Path
import sys
from live_store import verify
d = Path(sys.argv[1])
cases = [(n, mode) for n in (65, 1518, 64, 1517) for mode in (1, 2)]
print(verify(cases, (d/"probe.bin").read_bytes(), (d/"probe.access").read_text()))
PY
watch_test sweep
tail -n 2 "$out/sweep.log"
