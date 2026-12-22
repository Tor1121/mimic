#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Only for early archives with checksums but no copies of PNL, VH and JSON_H.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
id=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
work=$(realpath "${1:?staged chip}")
reports=$(realpath "${2:?reports}")
database=$(realpath "${3:?database}")
physical=$(realpath "${4:?physical}")
check_views() {
    python3 -B "$here/headers.py" "$1" "$work" "$reports" "$database" "$physical"
}
what=$(check_views prepare)
if [[ "$what" == intact ]]; then exit 0; fi
test "$what" == needed
cd "$work/chip"
mkdir -p runs/early runs/port
run_tool() {
    docker run --rm --network none -v "${PDK_ROOT:?}:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" "$id" "$@"
}
one_step() {
    local tag=$1 step=$2
    shift 2
    run_tool python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
        --run-tag "$tag" --force-run-dir "$PWD/runs/$tag" --hide-progress-bar -j 2 src/config_merged.json \
        --from "$step" --to "$step" "$@" >"../evidence/$tag.log" 2>&1 || { tail -20 "../evidence/$tag.log";exit 1; }
}
run_tool openroad -exit -no_splash header-input/write.tcl
one_step early Yosys.JsonHeader
check_views port
one_step port Odb.WriteVerilogHeader --with-initial-state "$PWD/header-input/port.json"
check_views finish
