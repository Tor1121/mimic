#!/usr/bin/env bash
# WORK IN PROGRESS (December 10): is the routed netlist the same circuit as
# the Verilog?
#
#   verif/equiv/run.sh <routed netlist .nl.v> <cell library .lib> [work dir]
#
# How it goes about it:
#   1. Yosys reads the Verilog (src/) and, separately, the netlist on the
#      library's own description of every cell (the .lib file).
#   2. Every latch (the library's cell, named in the Verilog) and every
#      flip-flop is taken out of both, and its pins become ports with the
#      same names on both sides (cut_registers.py, pair_leftover.py).
#   3. What is left has no memory, and a solver proves port by port that
#      both sides compute the same thing.
#
# State: on main's build of December 9 (gds run 48419444240) all 2,726
# latches and 2,315 of the 2,317 registers are matched (11 of them stored
# inverted, found by what they depend on). The two that are not are the
# state of the Manchester receiver, which synthesis re-encoded from two
# bits to three flip-flops; everything that depends on it is unproven
# until that encoding is handled. No result of this script is a claim yet.
set -euo pipefail
NL="$(realpath "$1")"; LIB="$(realpath "$2")"; W="${3:-/tmp/equiv}"
HERE="$(cd "$(dirname "$0")" && pwd)"; S="$HERE/../../src"
mkdir -p "$W"; cd "$W"
SRCS="$(python3 - "$HERE/../../info.yaml" "$S" <<'PY'
import re, sys
text = open(sys.argv[1]).read()
names = re.findall(r'^\s*-\s*"([^"]+\.v)"', text, re.M)
print(" ".join("%s/%s" % (sys.argv[2], n) for n in names))
PY
)"
cat > gold.ys <<YS
read_liberty -lib $LIB
read_verilog -DMIMIC_IHP_CELLS -I$S $SRCS
hierarchy -check -top tt_um_tor1121_mimic
proc; flatten; opt_clean; memory_map; opt -fast; dffunmap; simplemap t:\$dff t:\$adff; splitnets; opt_clean
expose -evert t:sg13cmos5l_dlhrq_1
opt_clean
write_rtlil gold.il
techmap; opt -nodffe -nosdff; opt_clean
write_rtlil gold_opt.il
YS
cat > gate.ys <<YS
read_liberty -ignore_miss_func $LIB
blackbox sg13cmos5l_dlhrq_1
read_verilog $NL
hierarchy -check -top tt_um_tor1121_mimic
rename -hide tt_um_tor1121_mimic/t:* tt_um_tor1121_mimic/t:sg13cmos5l_dlhrq_1 %d
flatten; opt_clean; splitnets; opt_clean
expose -evert t:sg13cmos5l_dlhrq_1
opt_clean
write_rtlil gate.il
YS
cat > prove.ys <<YS
read_rtlil gold_cut.il
rename tt_um_tor1121_mimic gold
read_rtlil gate_cut.il
rename tt_um_tor1121_mimic gate
equiv_make gold gate eq
hierarchy -top eq
async2sync
equiv_simple
tee -o status.txt equiv_status
YS
yosys -q -l gold.log gold.ys
yosys -q -l gate.log gate.ys
python3 "$HERE/cut_registers.py" gold.il /dev/null names.txt > /dev/null
python3 "$HERE/cut_registers.py" gold_opt.il /dev/null names_opt.txt > /dev/null
python3 - <<'PY'
a = {}
for f in ("names.txt", "names_opt.txt"):
    for line in open(f):
        t = line.split()
        a.setdefault(t[0], set()).update(t[1:])
open("names_all.txt", "w").write("".join(" ".join([k] + sorted(v)) + "\n" for k, v in sorted(a.items())))
PY
: > pairs.txt
for round in 1 2 3 4 5 6; do
    python3 "$HERE/cut_registers.py" gate.il gate_cut.il gate_names.txt names_all.txt "" pairs.txt > cut_gate.txt || true
    cut -d' ' -f1 gate_names.txt > matched.txt
    python3 "$HERE/cut_registers.py" gold.il gold_cut.il /dev/null "" matched.txt > cut_gold.txt || true
    python3 "$HERE/cut_registers.py" gold_opt.il gold_opt_cut.il /dev/null "" matched.txt > /dev/null || true
    python3 "$HERE/pair_leftover.py" gold_opt_cut.il gate_cut.il > new_pairs.txt 2> unpaired.txt || true
    [ -s new_pairs.txt ] || break
    cat new_pairs.txt >> pairs.txt
done
head -1 cut_gold.txt; head -1 cut_gate.txt; cat unpaired.txt
yosys -q -l prove.log prove.ys
grep -A2 "^Found" status.txt
