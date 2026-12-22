#!/bin/sh
# Symbolic combinational check. Fail if any state remains in the query.
set -eu
cd "$(dirname "$0")/.."
for machine in ${MACHINES:-0 1 2 3}; do
    echo "Checking 65536 words, all side-set settings, machine $machine"
    yosys -Q -T -p "
        read_verilog -formal ../../src/mimic_sm.v
        chparam -set SM_ID $machine -set MRX $((machine == 0)) mimic_sm
        read_verilog -formal -sv program/reference.sv
        proc
        expose -input mimic_sm/w:instr mimic_sm/w:evaluate mimic_sm/w:phase mimic_sm/w:isr_cnt mimic_sm/w:osr_cnt
        expose -input mimic_sm/w:x mimic_sm/w:y mimic_sm/w:isr mimic_sm/w:osr
        expose mimic_sm/w:op mimic_sm/w:arg mimic_sm/w:idx mimic_sm/w:hi mimic_sm/w:ds mimic_sm/w:n
        expose mimic_sm/w:src_sel mimic_sm/w:irqn mimic_sm/w:pin_idx mimic_sm/w:delay_field mimic_sm/w:ss_field
        expose mimic_sm/w:ss_active mimic_sm/w:ss_pins mimic_sm/w:ss_dirs mimic_sm/w:ss_val32
        expose mimic_sm/w:wp mimic_sm/w:wd mimic_sm/w:load_x mimic_sm/w:load_y mimic_sm/w:exec_new
        expose mimic_sm/w:jump mimic_sm/w:mov_val mimic_sm/w:src_val mimic_sm/w:push mimic_sm/w:pop_instr mimic_sm/w:stall
        expose pio_step/w:op pio_step/w:arg pio_step/w:field pio_step/w:literal pio_step/w:timing
        expose pio_step/w:source pio_step/w:n pio_step/w:flag pio_step/w:side_mask pio_step/w:side_value
        read_verilog -formal -sv -DMACHINE=$machine program/decode.sv
        prep -top decode -flatten
        chformal -lower
        opt -full
        check -assert
        select -assert-none t:\$*ff* t:\$*latch*
        select -assert-any t:\$assert
        sat -verify -prove-asserts -show-inputs
    "
done
