#!/usr/bin/env bash
# Use CPython 3.12, pytest, CMake and Verilator. From the review checkout run
#   repo=$PWD
#   W=$(mktemp -d)
#   mkdir "$W/judge" && (cd "$W/judge" && sh "$repo/verif/heldout/build5.sh")
#   bash "$repo/verif/heldout/review5/export.sh" "$W"
#   bash "$repo/verif/heldout/review5/run.sh" "$W"
# Raw results and per-test logs remain in W. Regenerate the summary beside this script.
set -euo pipefail
ROUND_WORK=$(realpath "$1")
export ROUND_WORK
cd "$(dirname "$0")"
w=$ROUND_WORK
export PYTHONDONTWRITEBYTECODE=1
python3 history.py "$w" > history.txt
python3 inputs.py "$w" > inputs.tsv
python3 loads.py "$w" > loads.tsv
python3 transport.py "$w" > transport.txt 2>"$w/transport.log"
python3 missing.py "$w" > missing.txt
python3 regency.py "$w" > regency.txt 2>"$w/regency.log"
make -C "$w/first/verif/replay" OBJ="$w/obj_dir"
export REPLAY_SIM="$w/obj_dir/Vreplay_top"

# Separate processes keep the second judge's module assignments isolated.
replay_group() {
    export ROUND_PHASE=$1 REPLAY_LOG="$w/$1.$2.log"
    export PYTHONPATH="$w/$1/verif/replay:$w/$1/sw"
    # Split the four long tail cases into their own first-round batch.
    ROUND_NAMES=$(awk -v phase="$1" -v slot="$2" '
        { group = (NR-1)%2 }
        phase == "first" && group == 0 && NR >= 25 { group = 2 }
        group == slot' "$w/$1.names")
    export ROUND_NAMES
    : > "$REPLAY_LOG"
    python3 -m pytest -p no:cacheprovider -p recorder -q replay.py
}
pids=()
for phase in first second; do
    for slot in 0 1 2; do
        if [[ $phase == second && $slot == 2 ]]; then continue; fi
        replay_group "$phase" "$slot" > "$w/$phase.$slot.pytest" 2>&1 &
        pids+=("$!")
    done
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
cat "$w"/*.pytest
if ((failed)); then exit 1; fi
python3 compare.py "$w"
