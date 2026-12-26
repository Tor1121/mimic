#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
defines=-DINDUCT
depth=2
cover=
cover_check=
params=
expose=
step=
trace=tick
case ${1:-legacy} in
    legacy) ;;
    measured|measured-first|measured-reset|measured-cover)
        params="-set SUPPORT_COMPAT 1"
        expose="mimic_sm/w:instr mimic_sm/w:child_blocked mimic_sm/w:wait_index mimic_sm/w:poll_irq"
        step=program/measured_step.sv
        defines="-DMEASURED -DINDUCT"
        trace=$1
        case $1 in
            measured-first) defines="-DMEASURED -DFIRST" ;;
            measured-reset) defines=-DMEASURED; depth=4 ;;
            measured-cover)
                defines="-DMEASURED -DMEASURED_COVERS"
                depth=5
                cover=-c
                cover_check='select -assert-count 6 t:$cover'
                ;;
        esac
        ;;
    *) echo "Usage: $0 [legacy|measured|measured-first|measured-reset|measured-cover]" >&2; exit 2 ;;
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
        read_verilog -formal -sv $defines -DMACHINE=2'd$machine program/reference.sv $step program/compare.sv
        prep -top compare -flatten
        async2sync
        chformal -lower
        opt -full
        check -assert
        select -assert-any t:\$assert
        $cover_check
        dffunmap
        write_smt2 -wires $work/step.smt2
    "
    # With INDUCT, check reset or an arbitrary invariant state and its
    # successor. The bounded diagnostics and covers start at reset with
    # power-on settings (measured-first) or symbolic inputs.
    yosys-smtbmc $cover -s bitwuzla --presat --unroll --noprogress -t "$depth" \
        --dump-vcd "$trace-$machine${cover:+-%}.vcd" "$work/step.smt2"
done
