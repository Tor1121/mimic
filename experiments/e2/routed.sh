#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Extra gate checks on a fully reviewed E2 layout. Keep each suite separate.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
lab="$here/../design3"
work=$(realpath "${1:?layout}")
suite=${2:?logic, gate, commands, reply, or tracking}
export PDK=ihp-sg13cmos5l PYTHONDONTWRITEBYTECODE=1 FST=-none
: "${PDK_ROOT:?}"
meta=$work/evidence
out=$meta/$suite
test ! -e "$out"
python3 -B "$here/physical.py" "$work" review | cmp - "$meta/e2.json"
case "$suite" in
    logic|gate)
        bash "$lab/layout/post.sh" "$work" "$suite" "$out"
        ;;
    commands|reply|tracking)
        # A clean checkout with the staged command driver. The test Makefile
        # takes the gate netlist from the reviewed layout, with no re-synthesis.
        firmware=command
        modules=dual_crc_pins,reset_pins,image_pins
        if [[ $suite == reply ]]; then
            firmware=board
            modules=reply_pins
        elif [[ $suite == tracking ]]; then
            firmware=tracking
            modules=tracking_pins
        fi
        cmd=$work/$firmware-chip
        mkdir "$out" "$cmd"
        read -r tree source < <(python3 -B - "$here" "$firmware" <<'PY'
from pathlib import Path
import json, hashlib, sys
root = Path(sys.argv[1])
tree = json.loads((root / "identity.json").read_text())["layers"][0][2]
for recipe in ("command", "reply", "board", "tracking"):
    firmware = json.loads((root / (recipe+".json")).read_text())
    if firmware["parent"] != tree:
        sys.exit("Changed firmware input")
    part, digest, tree = firmware["layer"]
    if digest != hashlib.sha256((root/part).read_bytes()).hexdigest():
        sys.exit("Changed firmware")
    if recipe == sys.argv[2]:
        break
print(tree, json.loads((root / "identity.json").read_text())["src"])
PY
)
        test "$(git -C "$here/../.." rev-parse "$tree:src")" = "$source"
        git -C "$here/../.." archive "$tree" -- src test sw | tar xf - -C "$cmd"
        nl=("$work"/chip/runs/wokwi/final/nl/*.nl.v)
        test "${#nl[@]}" = 1
        cd "$cmd/test"
        ln -s "${nl[0]}" gate_level_netlist.v
        sha256sum gate_level_netlist.v >"$out/netlist.sha256"
        export PYTHONPATH="$here:$lab/overlap:$here/../..:$cmd/sw/tests"
        unset COCOTB_TEST_FILTER COCOTB_TESTCASE TESTCASE MODULE VERILOG_SOURCES COMPILE_ARGS
        make SIM=icarus GATES=yes WAVES=0 COCOTB_RESULTS_FILE="$out/tests.xml" \
            COCOTB_TEST_MODULES="$modules" 2>&1 | tee "$out/gates.log"
        sha256sum --check "$out/netlist.sha256"
        echo "$suite" >"$out/finished"
        ;;
    *) echo "Unknown gate suite $suite" >&2; exit 1 ;;
esac
python3 -B "$here/routed.py" "$work" "$suite" | tee "$out/e2-check.json"
