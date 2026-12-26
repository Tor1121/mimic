# Keep the asynchronous clear diagnostic separate from SDF generation.
set reset_paths [expr {[info exists ::env(RESET_PATHS)] && $::env(RESET_PATHS) eq "1"}]
if {$reset_paths} {
    sta::set_preset_clr_arcs_enabled 1
}
set corner $::env(CORNER)
set ref $::env(REF)
set sub $::env(SUB)
set cell [dict get {slow slow_1p08V_125C typ typ_1p20V_25C fast fast_1p32V_m40C} $corner]
set ram [string map {m40C m55C} $cell]
read_liberty $ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_${cell}.lib
read_liberty $ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x32_c2_bm_bist_${ram}.lib
read_verilog $::env(NL)
link_design tt_um_tor1121_mimic
read_spef [glob $sub/*.spef]
create_clock -name clk -period 20.833333 [get_ports clk]
set_propagated_clock [all_clocks]
report_parasitic_annotation -report_unannotated
if {$reset_paths} {
    set_input_delay -clock clk 0 [get_ports rst_n]
    foreach delay {max min} {
        puts "Reset to OE $delay"
        report_checks -fall_from [get_ports rst_n] -fall_to [get_ports uio_oe*] \
            -path_delay $delay -unconstrained -group_path_count 8 -endpoint_path_count 1 -digits 4
    }
} elseif {[info exists ::env(ACTIVITY)] && $::env(ACTIVITY) ne ""} {
    read_vcd -scope tb/user_project pins.vcd
    report_activity_annotation
    report_power -digits 8
} else {
    write_sdf -include_typ -divider . raw.sdf
}
