#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run checks only on the independently restored, matched views.
set -euo pipefail
lab=$(realpath "$(dirname "$0")/..")
work=$(realpath "${1:?restored trial}")
chip="$work/chip"
run="$chip/runs/wokwi"
suite="${2:?post-route suite}"
out=$(realpath -m "${3:?evidence directory}")
mkdir "$out"
export PYTHONDONTWRITEBYTECODE=1 PDK=ihp-sg13cmos5l
: "${PDK_ROOT:?pinned PDK}"
base=$PDK_ROOT/$PDK/libs.ref/sg13cmos5l_stdcell
top=tt_um_tor1121_mimic
nl=$run/final/nl/$top.nl.v
test -s "$nl"
cp "$work/evidence/verified.json" "$out/"
python3 - "$out/verified.json" "$run/final" <<'PY'
import hashlib, json, pathlib, sys
views = json.load(open(sys.argv[1]))["verified_sha256"]
root = pathlib.Path(sys.argv[2])
for name in ("def", "nl", "gds", "lef"):
    p, = (root/name).iterdir()
    with p.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != views[name]:
        raise ValueError(f"Unverified {p}")
    print(digest, p)
PY
case "$suite" in
    physical)
        bash "$lab/layout/physical.sh" "$work" "$out"
        ;;
    logic)
        lib=$base/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
        sha256sum "$nl" "$lib" >"$out/equivalence.sha256"
        eq=$chip/verif/equiv
        for fill in zero one; do
            FILL=$fill bash "$eq/run.sh" "$nl" "$lib" "$work/eq-$fill" 2>&1 | tee "$out/$fill.log"
            cp "$work/eq-$fill/cec.log" "$out/$fill.cec"
            grep -q "Networks are equivalent" "$out/$fill.cec"
        done
        python3 -B "$eq/plant.py" "$nl" "$work/wrong.nl.v" | tee "$out/fault.txt"
        sha256sum "$work/wrong.nl.v" >>"$out/equivalence.sha256"
        if FILL=zero bash "$eq/run.sh" "$work/wrong.nl.v" "$lib" "$work/eq-wrong" >"$out/wrong.log" 2>&1; then
            echo "Accepted a changed gate" >&2
            exit 1
        fi
        cp "$work/eq-wrong/cec.log" "$out/wrong.cec"
        grep -Eq "Verification failed|are NOT EQUIVALENT" "$out/wrong.cec"
        ;;
    gate)
        python3 -B "$lab/checks/pins.py" "$chip" "$out/pins" chip features --gates "$nl"
        ;;
    overlay)
        python3 -B "$lab/pico/scan_pins.py" "$chip" --sdk --gates "$nl" | tee "$out/overlay.json"
        python3 -B "$lab/checks/pins.py" "$chip" "$out/pins" pages --gates "$nl"
        ;;
    links)
        python3 -B "$lab/checks/pins.py" "$chip" "$out/pins" overlap reports --gates "$nl"
        ;;
    return)
        python3 -B "$lab/checks/pins.py" "$chip" "$out/pins" retry recover return --gates "$nl"
        ;;
    inherited)
        variant=$(cat "$work/evidence/variant.txt")
        python3 -B "$lab/checks/inherited.py" "$chip" "$variant" --gates "$nl" > "$out/inherited.json"
        ;;
    additional)
        python3 -B "$lab/checks/pins.py" "$chip" "$out/pins" additional --gates "$nl"
        ;;
    pair)
        python3 -B "$lab/link/pair_pins.py" "$chip" 7fc3ff018000a601 bad-7fc3ff018000a601 \
            --gates "$nl" --traces "$out/traces" | tee "$out/pair.jsonl"
        ;;
    precheck)
        # Keep the input names expected by the pinned checker. It discovers
        # the unchanged info.yaml in this directory.
        bundle="$work/submission"
        mkdir "$bundle"
        cp "$chip/info.yaml" "$bundle"
        cp "$run/final/gds/$top.gds" "$bundle"
        cp "$run/final/lef/$top.lef" "$bundle"
        cp "$nl" "$bundle/$top.v"
        sha256sum "$bundle/"* >"$out/submission.sha256"
        cd "$chip/tt/precheck"
        test ! -e reports/results.xml
        nix-build
        rc=0
        nix-shell --run "python precheck.py --gds '$bundle/$top.gds' --tech $PDK" >"$out/precheck.log" 2>&1 || rc=$?
        tail -40 "$out/precheck.log"
        cp reports/results.* "$out"
        test "$rc" == 0
        python3 -B "$lab/layout/prechecks.py" "$out/results.xml" | tee "$out/names.json"
        ;;
    *) echo "Unknown post-layout check: $suite" >&2; exit 2 ;;
esac
echo "$suite" >"$out/finished"
