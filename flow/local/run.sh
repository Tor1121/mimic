#!/usr/bin/env bash
# flow/local/run.sh <name> [density] [grt adjustment]
# Needs: OPENROAD (path to the binary or wrapper), PDK_REF (libs.ref of
# ihp-sg13cmos5l), TT_TOOLS (a checkout of TinyTapeout/tt-support-tools), and
# a netlist from flow/gl_netlist.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
NAME="$1"
export DENSITY="${2:-0.50}" ADJ="${3:-0.30}"
export NETLIST="${NETLIST:-$ROOT/flow/reports/chip_gl.v}"
export TEMPLATE="${TT_TOOLS:?}/tech/ihp-sg13cmos5l/def/tt_block_8x4_pgvdd.def"
export OUT="$ROOT/flow/local/$NAME"
: "${PDK_REF:?}"
"${OPENROAD:?}" -exit -threads "$(nproc)" "$ROOT/flow/local/pnr.tcl" > "$OUT.log" 2>&1 || true
grep -E "Design area|^Metal[234] |^Total  |GRT-0018|GPL-1012|ERROR" "$OUT.log" | tail -12
