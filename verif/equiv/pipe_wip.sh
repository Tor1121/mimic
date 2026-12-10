#!/usr/bin/env bash
# pipe.sh <netlist> <workdir>  (uses /tmp/eq/gold.il, gold_opt.il, gold_names_all.txt already made)
# env: CODES=<file> to force a code table, PAIRS_EDIT=<sed expr> to spoil the pairs
set -uo pipefail
NL="$(realpath "$1")"; W="$2"; E=/tmp/eq; mkdir -p "$W"; cd "$W"
sed "s#NETLIST#$NL#" $E/prep_gate.ys | sed "s#write_rtlil gate.il#write_rtlil $W/gate.il#" > gate.ys
yosys -q -l gate.log gate.ys || exit 9
: > pairs.txt
for round in 1 2 3 4 5 6; do
  python3 $E/cut_registers.py gate.il gate_cut.il gate_names.txt $E/gold_names_all.txt "" pairs.txt > cut_gate.txt
  cut -d' ' -f1 gate_names.txt > matched.txt
  python3 $E/cut_registers.py $E/gold_opt.il gold_opt_cut.il /dev/null "" matched.txt > /dev/null
  python3 $E/pair_leftover.py gold_opt_cut.il gate_cut.il > new_pairs.txt 2> unpaired.txt
  [ -s new_pairs.txt ] || break
  cat new_pairs.txt >> pairs.txt
done
[ -n "${PAIRS_EDIT:-}" ] && sed -i "$PAIRS_EDIT" pairs.txt
python3 $E/find_encoding.py gold_opt_cut.il gate_cut.il > codes.txt 2> codes_err.txt
[ -n "${CODES:-}" ] && cp "$CODES" codes.txt
python3 $E/cut_registers.py gate.il gate_cut.il gate_names.txt $E/gold_names_all.txt "" pairs.txt codes.txt > cut_gate.txt; rc1=$?
cut -d' ' -f1 gate_names.txt > matched.txt
python3 $E/cut_registers.py $E/gold.il gold_cut.il /dev/null "" matched.txt "" codes.txt > cut_gold.txt; rc2=$?
head -1 cut_gold.txt; head -1 cut_gate.txt; grep -h "PROBLEM\|LEFT" cut_gold.txt cut_gate.txt | head -5
for side in gold gate; do
  fill=""; [ $side = gold ] && fill="setundef -${FILL:-zero}; opt -fast;"
  printf 'read_rtlil %s_cut.il\nhierarchy -top tt_um_tor1121_mimic\nflatten; techmap; opt -fast; %s aigmap; %s opt_clean\nwrite_aiger -symbols %s.aig\n' $side "$fill" "${fill%% opt -fast;}" $side > aig_$side.ys
  yosys -q -l aig_$side.log aig_$side.ys || { echo "aig $side failed"; tail -1 aig_$side.log; }
done
cmp <(strings gold.aig | grep -a "^[io][0-9]* " | sed 's/^[io][0-9]* //' ) <(strings gate.aig | grep -a "^[io][0-9]* " | sed 's/^[io][0-9]* //') > /dev/null && echo "same port names in the same order: $(strings gold.aig | grep -ac '^[io][0-9]* ')" || echo "PORT NAMES DIFFER"
timeout 900 yosys-abc -c "cec gold.aig gate.aig" 2>&1 | tail -3 | cut -c1-300
echo "cut rc: $rc2 $rc1"
