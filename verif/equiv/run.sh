#!/usr/bin/env bash
# Is the routed netlist the same circuit as the Verilog?
#
#   verif/equiv/run.sh <routed netlist .nl.v> <cell library .lib> [work dir] [src dir]
#
# How it goes about it (docs/verification.md, layer 9, has the reasons):
#   1. Yosys reads the Verilog and, separately, the netlist on the library's
#      own description of every cell (the .lib file).
#   2. Every memory element is taken out of both and its pins become ports
#      with the same names on both sides: latches, clock gates and SRAM by
#      their instance names, the flip-flops by the registers they are
#      (cut_registers.py, pair_leftover.py, find_encoding.py).
#   3. What is left has no memory. Both sides are written as AIGER and ABC's
#      equivalence checker compares them, port by port by name.
# Exit code 0 only if ABC says the two are equivalent and nothing was left
# unmatched. FILL=one takes every undefined value of the Verilog as 1
# instead of 0 (the build's job runs both).
set -uo pipefail
NL="$(realpath "$1")"; LIB="$(realpath "$2")"; W="${3:-/tmp/equiv}"
HERE="$(cd "$(dirname "$0")" && pwd)"; S="$(realpath "${4:-$HERE/../../src}")"
TOP=tt_um_tor1121_mimic
mkdir -p "$W"; cd "$W"
read -r SRCS MACROS DEFS <<<"$(python3 - "$S" <<'PY'
import json, re, sys, os
s = sys.argv[1]
names = re.findall(r'^\s*-\s*"([^"]+\.v)"', open(os.path.join(s, "..", "info.yaml")).read(), re.M)
macros = [n for n in names if n.startswith("RM_IHPSG13")]
defs = json.load(open(os.path.join(s, "config.json"))).get("VERILOG_DEFINES", [])
print(",".join(os.path.join(s, n) for n in names if n not in macros) or "-",
      ",".join(os.path.join(s, n) for n in macros) or "-",
      ",".join("-D" + d for d in defs) or "-")
PY
)"
SRCS="${SRCS//,/ }"; DEFS="${DEFS//,/ }"; [ "$DEFS" = "-" ] && DEFS=""
BOX="t:sg13cmos5l_dlhrq_1 t:sg13cmos5l_lgcp_1"; READMAC=""
if [ "$MACROS" != "-" ]; then
    READMAC="read_verilog -lib ${MACROS//,/ }"
    BOX="$BOX t:RM_IHPSG13_*"
fi
cat > gold.ys <<YS
read_liberty -lib $LIB
$READMAC
read_verilog $DEFS -I$S $SRCS
hierarchy -check -top $TOP
proc; flatten; opt_clean; memory_map; opt -fast; dffunmap; simplemap t:\$dff t:\$adff; splitnets; opt_clean
expose -evert $BOX
opt_clean
write_rtlil gold.il
techmap; opt -nodffe -nosdff; opt_clean
write_rtlil gold_opt.il
YS
cat > gate.ys <<YS
# The clock gate contains a latch. Keep its port declaration even though
# read_liberty skips its state function. Compare CLK and GATE at each
# instance and use the same free GCLK on both sides, as for latch Q.
read_liberty -lib $LIB
read_liberty -ignore_miss_func $LIB
blackbox sg13cmos5l_dlhrq_1
$READMAC
read_verilog $NL
hierarchy -check -top $TOP
rename -hide $TOP/t:* $TOP/t:sg13cmos5l_dlhrq_1 %d $TOP/t:sg13cmos5l_lgcp_1 %d $TOP/t:RM_IHPSG13_* %d
flatten; opt_clean; splitnets; opt_clean
expose -evert $BOX
opt_clean
write_rtlil gate.il
YS
yosys -q -l gold.log gold.ys || { echo "FAILED: reading the Verilog"; tail -2 gold.log; exit 2; }
yosys -q -l gate.log gate.ys || { echo "FAILED: reading the netlist"; tail -2 gate.log; exit 2; }
CUT="python3 $HERE/cut_registers.py"
$CUT gold.il /dev/null names.txt > cut_first.txt
# These scripts read Yosys's text form of a design (RTLIL) as the 2026-06-01 tools write it. A
# Yosys that writes it another way must give no verdict at all, and say why, at once.
if ! [ -s names.txt ] || grep -q PROBLEM cut_first.txt; then
    echo "FAILED: the flip-flops of the Verilog were not recognised in the output of $(yosys -V | cut -d' ' -f1-2)."
    echo "        verif/equiv reads the text form written by the oss-cad-suite of 2026-06-01; no verdict."
    exit 2
fi
$CUT gold_opt.il /dev/null names_opt.txt > /dev/null
python3 - <<'PY'
a = {}
for f in ("names.txt", "names_opt.txt"):
    for line in open(f):
        t = line.split()
        a.setdefault(t[0], set()).update(t[1:])
open("names_all.txt", "w").write("".join(" ".join([k] + sorted(v)) + "\n" for k, v in sorted(a.items())))
PY
# 1. by name. A flip-flop left over that carries a bit's name of a register the Verilog has
#    ("last_rd[2]" where the Verilog has last_rd[1:0]) means that register was re-encoded and its
#    names mean something else in the netlist: none of its bits is matched by name.
: > unmatch.txt; : > pairs.txt; : > codes.txt; : > absent.txt
$CUT gate.il gate_cut.il gate_names.txt --gold-names names_all.txt > cut_gate.txt
python3 - <<'PY'
import re
regs = [l.split()[0] for l in open("names_all.txt")]
bases = {}
for r in regs:
    bases.setdefault(re.sub(r"\[\d+\]$", "", r), []).append(r)
out = set()
for line in open("cut_gate.txt"):
    if line.startswith("LEFT:"):
        for name in line.split()[1:]:
            b = re.sub(r"\[\d+\]$", "", name)
            if b != name and b in bases:
                out.update(bases[b])
open("unmatch.txt", "w").write("\n".join(sorted(out)) + ("\n" if out else ""))
PY
gate_cut() { $CUT gate.il gate_cut.il gate_names.txt --gold-names names_all.txt --unmatch unmatch.txt --pairs pairs.txt --codes codes.txt --absent absent.txt > cut_gate.txt; rc1=$?; cut -d' ' -f1 gate_names.txt > matched.txt; }
gate_cut
# 2. by running both sides: re-encoded states, and registers stored inverted
$CUT gold_opt.il gold_opt_cut.il /dev/null --only matched.txt > /dev/null
python3 "$HERE/find_encoding.py" gold_opt_cut.il gate_cut.il > codes_found.txt 2> codes_err.txt
[ -n "${CODES:-}" ] && cp "$CODES" codes_found.txt
grep -v '^pair ' codes_found.txt > codes.txt
sed -n 's/^pair //p' codes_found.txt > pairs.txt
# 3. what is still left, by what its next value depends on, in rounds
for round in 1 2 3 4 5 6 7 8; do
    gate_cut
    $CUT gold_opt.il gold_opt_cut.il /dev/null --only matched.txt --codes codes.txt > /dev/null
    python3 "$HERE/pair_leftover.py" gold_opt_cut.il gate_cut.il > new_pairs.txt 2> unpaired.txt
    [ -s new_pairs.txt ] || break
    cat new_pairs.txt >> pairs.txt
done
[ -n "${PAIRS_EDIT:-}" ] && sed -i "$PAIRS_EDIT" pairs.txt
# 4. registers of the Verilog for which the netlist has no flip-flop: free inputs on both sides,
#    so the comparison passes only if nothing depends on them
gate_cut
$CUT gold.il /dev/null /dev/null --only matched.txt --codes codes.txt | sed -n 's/^LEFT: \(\S*\).*/\1/p' > absent.txt
gate_cut
$CUT gold.il gold_cut.il /dev/null --only matched.txt --codes codes.txt --absent absent.txt > cut_gold.txt; rc2=$?
head -1 cut_gold.txt | sed 's/^gold.il/the Verilog/'; head -1 cut_gate.txt | sed 's/^gate.il/the netlist/'
echo "single bits paired (by running both sides, or by what they depend on): $(wc -l < pairs.txt); re-encoded states: $(grep -c '^group' codes.txt); absent from the netlist: $(wc -l < absent.txt)"
grep -h "PROBLEM\|LEFT" cut_gold.txt cut_gate.txt | head -20
for side in gold gate; do
    fill=""; [ $side = gold ] && fill="setundef -${FILL:-zero}; opt -fast;"
    printf 'read_rtlil %s_cut.il\nhierarchy -top %s\nflatten; techmap; opt -fast; %s aigmap; %s opt_clean\nwrite_aiger -symbols %s.aig\n' \
        $side $TOP "$fill" "${fill%% opt -fast;}" $side > aig_$side.ys
    yosys -q -l aig_$side.log aig_$side.ys || { echo "FAILED: writing the $side side"; tail -1 aig_$side.log; exit 2; }
done
python3 - <<'PY' || exit 3
import re, sys
def names(p):
    b = open(p, "rb").read()
    tail = b[b.rfind(b"\ni0 ") + 1:].decode("latin1").split("\n")
    return ({l.split(" ", 1)[1] for l in tail if re.match(r"i\d+ ", l)},
            {l.split(" ", 1)[1] for l in tail if re.match(r"o\d+ ", l)})
gi, go = names("gold.aig"); hi, ho = names("gate.aig")
print("ports with the same names on both sides: %d inputs, %d outputs" % (len(gi & hi), len(go & ho)))
if gi != hi or go != ho:
    print("PORTS DIFFER:", sorted(gi ^ hi)[:5], sorted(go ^ ho)[:5]); sys.exit(1)
PY
timeout 1800 yosys-abc -c "cec gold.aig gate.aig" > cec.log 2>&1
tail -3 cec.log | cut -c1-400
grep -q "Networks are equivalent" cec.log && [ $rc1 = 0 ] && [ $rc2 = 0 ] && ! grep -q "LEFT\|PROBLEM" cut_gold.txt cut_gate.txt
