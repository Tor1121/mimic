#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
defines=-DINDUCT
depth=2
cover=
cover_check=
control=
params=
expose=
step=
trace=tick
case ${1:-legacy} in
    legacy) ;;
    off) params="-set SUPPORT_COMPAT 1"; trace=off ;;
    measured|measured-first|measured-reset|measured-cover|without-exec|without-carry|without-split)
        params="-set SUPPORT_COMPAT 1"
        expose="mimic_sm/w:div_late mimic_sm/w:instr mimic_sm/w:child_blocked mimic_sm/w:wait_index mimic_sm/w:poll_irq"
        step=program/measured_step.sv
        defines="-DMEASURED -DINDUCT"
        trace=$1
        case $1 in
            measured-first) defines="-DMEASURED -DFIRST" ;;
            measured-reset) defines=-DMEASURED; depth=4 ;;
            # Negative controls use the original chip and reset harness.
            # Disable exactly one reference rule, leaving assertions intact.
            without-exec)  control=SPEND_EXEC; word=a180; depth=3 ;;
            without-carry) control=LATE_CARRY; word=a042; depth=4 ;;
            without-split) control=SPLIT_INPUTS; word=00c2; depth=3 ;;
            measured-cover)
                defines="-DMEASURED -DMEASURED_COVERS"
                depth=6
                cover=-c
                cover_check='select -assert-count 16 t:$cover'
                ;;
        esac
        ;;
    *) echo "Usage: $0 [legacy|off|measured|measured-first|measured-reset|measured-cover|without-exec|without-carry|without-split]" >&2; exit 2 ;;
esac
if [ -n "$control" ]; then
    defines=-DMEASURED
    control="chparam -set $control 0 measured_step
        setattr -set keep 1 compare/w:new_pc compare/w:new_delay compare/w:new_remaining"
fi
work=$(mktemp -d)
trap 'rm -f "$work/step.smt2"; rmdir "$work"' EXIT
for machine in ${MACHINES:-0 1 2 3}; do
    echo "$trace for machine $machine"
    solve="dffunmap; write_smt2 -wires $work/step.smt2"
    if [ -n "$control" ]; then
        # Divider 1.5, pad 0 high only on pads_now. Require a witness,
        # so solver errors and vacuous successes fail the test.
        solve="sat -seq $depth -set-assumes -set enabled 1 -set inject 0 \
            -set restart_div 0 -set clkdiv 98304 -set execctrl 126976 \
            -set pinctrl 0 -set pins 0 -set pads_now 1 -set fetched 16'h$word \
            -prove-asserts -falsify -show fetched,pins,pads_now,clkdiv \
            -show pc,delay,div_cnt,div_frac,div_late \
            -show new_pc,new_delay,new_remaining -dump_vcd $trace-$machine.vcd"
    fi
    yosys -Q -T -p "
        read_verilog -formal ../../src/mimic_sm.v
        chparam -set SM_ID $machine -set MRX $((machine == 0)) $params mimic_sm
        proc
        expose mimic_sm/w:stall mimic_sm/w:div_cnt mimic_sm/w:div_frac mimic_sm/w:exec_instr mimic_sm/w:cod_tx_flip mimic_sm/w:active mimic_sm/w:evaluate $expose
        read_verilog -formal -sv $defines -DMACHINE=2'd$machine program/reference.sv $step program/compare.sv
        $control
        prep -top compare -flatten
        async2sync
        chformal -lower
        opt -full
        check -assert
        select -assert-any t:\$assert
        $cover_check
        $solve
    "
    if [ -n "$control" ]; then continue; fi
    # With INDUCT, check reset or an arbitrary invariant state and its
    # successor. The bounded diagnostics and covers start at reset with
    # power-on settings (measured-first) or symbolic inputs.
    yosys-smtbmc $cover -s bitwuzla --presat --unroll --noprogress -t "$depth" \
        --dump-vcd "$trace-$machine${cover:+-%}.vcd" "$work/step.smt2"
done
