#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(realpath "$1")
manifest=$(realpath "$2")
logs=$PWD
test ! -f "replay.tsv"
mkdir streams
export CHECK_STREAMS="$logs/streams"
export REPLAY_SIM="$here/record.py"
export CHECK_SIM="$root/verif/replay/obj_dir/Vreplay_top"
export REPLAY_LOG="$logs/replay.tsv"
test -x "$CHECK_SIM"
export PYTHONDONTWRITEBYTECODE=1
mapfile -t cases < <(python3 -c 'import json,sys
for c in json.load(open(sys.argv[1])):
    print(c["case"])' "$manifest")
test "${#cases[@]}" -eq 67
cd "$root/sw"
export PYTHONPATH=../verif/replay:.
python3 -m pytest -q -rs -p no:cacheprovider -p recorder --tb=short "${cases[@]}" >"$logs/tests.log" 2>&1 || {
    tail -16 "$logs/tests.log"
    exit 1
}
tail -4 "$logs/tests.log"
grep -q '^67 passed in ' "$logs/tests.log"
