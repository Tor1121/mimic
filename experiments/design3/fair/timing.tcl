# SPDX-License-Identifier: Apache-2.0
# OpenSTA, one corner per invocation, mapped.v in the current directory.
# Intrinsic cell delay plus input capacitance. No routing, propagated clocks,
# process variation margin or input path budget. This is a controlled delta.
set ref "$::env(PDK_ROOT)/ihp-sg13cmos5l/libs.ref"
switch -- $::env(CORNER) {
    slow { set logic slow_1p08V_125C; set mem slow_1p08V_125C }
    fast { set logic fast_1p32V_m40C; set mem fast_1p32V_m55C }
    typ  { set logic typ_1p20V_25C;   set mem typ_1p20V_25C }
    default { error "choose slow, typ or fast" }
}
read_liberty "$ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_${logic}.lib"
read_liberty "$ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x16_c2_bm_bist_${mem}.lib"
read_verilog mapped.v
link_design mimic_store
create_clock -name core -period 20.833333 [get_ports clk]
set_clock_transition 0.15 [get_clocks core]
set_case_analysis 1 [get_ports rst_n]
set_input_delay -clock core 0 [all_inputs -no_clock]
set_input_transition 0.15 [all_inputs -no_clock]
set_output_delay -clock core 0 [all_outputs]
set grants [get_pins {pg_sm*/D pg_page*/D}]
set starts [all_registers -clock core -output_pins]
set ends [all_registers -clock core -data_pins]
set page_pins [get_ports {page_mask* page_val*}]
puts "Timing $logic [llength $grants] grant destinations [llength $starts] Q pins"
if {[llength $grants] != 7 || [llength $starts] < 230 || [llength $page_pins] != 40} {
    error "missing endpoints"
}
foreach mode {max min} {
    puts "store $mode"
    report_checks -path_delay $mode -from $starts -to $ends -digits 6
    puts "grant $mode"
    report_checks -path_delay $mode -from $starts -to $grants -digits 6
    puts "page_pins $mode"
    report_checks -path_delay $mode -from $page_pins -to $grants -digits 6
}
