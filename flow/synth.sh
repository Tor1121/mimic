#!/usr/bin/env bash
# Usage: flow/synth.sh <top> [name] [chparam args...]
#   flow/synth.sh mimic_core core
#   flow/synth.sh mimic_core core_2sm -set N_SM 2
# Needs: yosys on PATH, PDK_LIB pointing at the sg13cmos5l typical liberty file.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TOP="$1"; NAME="${2:-$1}"; shift; shift || true
LIB="${PDK_LIB:?set PDK_LIB to sg13cmos5l_stdcell_typ_1p20V_25C.lib}"
OUT="$ROOT/flow/reports/$NAME"
FILES="$(ls "$ROOT"/src/*.v | grep -v tb_ | tr '\n' ' ')"
PARAMS="$*"
sed -e "s|@SRC@|$ROOT/src|" -e "s|@FILES@|$FILES|" -e "s|@TOP@|$TOP|g" \
    -e "s|@LIB@|$LIB|g" -e "s|@OUT@|$OUT|" -e "s|@FLATTEN@|${FLATTEN-}|" \
    -e "s|@CHPARAM_DEFS@||" \
    -e "s|@LATCHMAP@|$(dirname "$(dirname "$(dirname "$(dirname "$LIB")")")")/libs.tech/librelane/sg13cmos5l_stdcell/latch_map.v|" \
    -e "s|^chparam @CHPARAMS@.*|$( [ -n "$PARAMS" ] && echo "chparam $PARAMS $TOP" || echo "# default parameters")|" \
    "$ROOT/flow/synth.ys.tpl" > "$OUT.ys"
yosys -q -l "$OUT.log" "$OUT.ys"
grep -E "Chip area|Number of cells|cells$" "$OUT.stat" | tail -3
