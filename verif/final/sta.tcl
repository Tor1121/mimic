set corner $::env(CORNER)
set ref $::env(REF)
set sub $::env(SUB)
set cell [dict get {slow slow_1p08V_125C typ typ_1p20V_25C fast fast_1p32V_m40C} $corner]
set ram [string map {m40C m55C} $cell]
read_liberty $ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_${cell}.lib
read_liberty $ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x16_c2_bm_bist_${ram}.lib
read_verilog $::env(NL)
link_design tt_um_tor1121_mimic
read_spef [glob $sub/*.spef]
create_clock -name clk -period 20.833333 [get_ports clk]
set_propagated_clock [all_clocks]
report_parasitic_annotation -report_unannotated
if {[info exists ::env(ACTIVITY)] && $::env(ACTIVITY) ne ""} {
    read_vcd -scope tb/user_project pins.vcd
    report_activity_annotation
    report_power -digits 8
} else {
    write_sdf -include_typ -divider . raw.sdf
}
