# SPDX-License-Identifier: Apache-2.0
# Relative comparison only. No budget for downstream arbitration or wire delay.
set lib "$::env(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib"
switch -- $::env(CORNER) {
    slow {set tag slow_1p08V_125C}
    fast {set tag fast_1p32V_m40C}
    typ {set tag typ_1p20V_25C}
    default {error "unknown corner"}
}
read_liberty "$lib/sg13cmos5l_stdcell_${tag}.lib"
read_verilog mapped.v
link_design mimic_sm
create_clock -name core -period 20.833333 [get_ports clk]
set_clock_transition 0.15 [get_clocks core]
set_case_analysis 1 [get_ports rst_n]
set_input_delay -clock core 0 [all_inputs -no_clock]
set_input_transition 0.15 [all_inputs -no_clock]
set_output_delay -clock core 0 [all_outputs]
set clocks [get_pins {u_x_gate/GATE u_y_gate/GATE}]
set regs [all_registers -clock core -data_pins]
set pads [get_ports {pins_val* pins_mask* dirs_val* dirs_mask*}]
set mem [get_ports mem_instr*]
set inj [get_ports -quiet direct_instr*]
puts "Timing $tag [llength $regs] D pins [llength $pads] pin outputs [llength $inj] direct inputs"
if {[llength $clocks] != 2 || [llength $regs] < 200 || [llength $pads] != 128 ||
    [llength $mem] != 16 || [llength $inj] ni {0 16}} {
    error "wrong endpoint count"
}
foreach mode {max min} {
    puts "all $mode"
    report_checks -path_delay $mode -digits 6
    puts "register $mode"
    report_checks -path_delay $mode -to $regs -digits 6
    puts "gate $mode"
    report_checks -path_delay $mode -to $clocks -digits 6
    puts "pins $mode"
    report_checks -path_delay $mode -to $pads -digits 6
    puts "memory $mode"
    report_checks -path_delay $mode -from $mem -digits 6
    if {[llength $inj]} {
        puts "direct $mode"
        report_checks -path_delay $mode -from $inj -digits 6
    }
}
