#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
defines=-DINDUCT
params=
expose=
trace=tick
case ${1:-legacy} in
    legacy) ;;
    measured|measured-first)
        params="-set SUPPORT_COMPAT 1"
        expose=mimic_sm/w:instr
        defines="-DMEASURED -DINDUCT"
        trace=$1
        if [ "$1" = measured-first ]; then defines="-DMEASURED -DFIRST"; fi
        ;;
    *) echo "Usage: $0 [legacy|measured|measured-first]" >&2; exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -f "$work/step.smt2"; rmdir "$work"' EXIT
for machine in ${MACHINES:-0 1 2 3}; do
    echo "$trace for machine $machine"
    yosys -Q -T -p "
        read_verilog -formal ../../src/mimic_sm.v
        chparam -set SM_ID $machine -set MRX $((machine == 0)) $params mimic_sm
        proc
        expose mimic_sm/w:stall mimic_sm/w:div_cnt mimic_sm/w:div_frac mimic_sm/w:exec_instr mimic_sm/w:cod_tx_flip mimic_sm/w:active mimic_sm/w:evaluate $expose
        read_verilog -formal -sv $defines -DMACHINE=2'd$machine program/reference.sv program/compare.sv
        prep -top compare -flatten
        async2sync
        chformal -lower
        opt -full
        check -assert
        select -assert-any t:\$assert
        dffunmap
        write_smt2 -wires $work/step.smt2
    "
    # With INDUCT, check reset or an arbitrary invariant state and its
    # successor. measured-first checks the first issue from reset instead.
    yosys-smtbmc -s bitwuzla --presat --unroll --noprogress -t 2 \
        --dump-vcd "$trace-$machine.vcd" "$work/step.smt2"
done
