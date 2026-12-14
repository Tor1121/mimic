#!/usr/bin/env bash
# Synthesize the whole chip with Yosys to a gate-level netlist of IHP cells
# (flow/reports/chip_gl.v) for a quick gate-level simulation. The sign-off
# netlist comes from the Tiny Tapeout flow; this one catches simulation /
# synthesis mismatches early.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LIB="${PDK_LIB:?set PDK_LIB to sg13cmos5l_stdcell_typ_1p20V_25C.lib}"
OUT="$ROOT/flow/reports"
LATCHMAP="$(dirname "$(dirname "$(dirname "$(dirname "$LIB")")")")/libs.tech/librelane/sg13cmos5l_stdcell/latch_map.v"
cat > "$OUT/chip_gl.ys" <<YS
read_liberty -lib $LIB
read_verilog -DMIMIC_IHP_CELLS -I$ROOT/src $(ls "$ROOT"/src/*.v | tr '\n' ' ')
synth -top tt_um_tor1121_mimic -flatten
opt -purge
dfflibmap -liberty $LIB
techmap -map $LATCHMAP
simplemap
abc -liberty $LIB
opt_clean -purge
hilomap -hicell sg13cmos5l_tiehi L_HI -locell sg13cmos5l_tielo L_LO
tee -o $OUT/chip_gl.stat stat -liberty $LIB
write_verilog -noattr -noexpr $OUT/chip_gl.v
YS
yosys -q -l "$OUT/chip_gl.log" "$OUT/chip_gl.ys"
grep -E "Chip area|cells$" "$OUT/chip_gl.stat" | tail -2
