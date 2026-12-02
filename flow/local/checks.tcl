# Which nets break the slew and capacitance limits in a placed run?
#   RUN=flow/local/<run> CORNER=slow_1p08V_125C openroad -exit flow/local/checks.tcl
set ref $::env(PDK_REF)
read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef
read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef
read_liberty $ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_$::env(CORNER).lib
read_def $::env(RUN)/placed.def
create_clock -name clk -period 40 [get_ports clk]
set_propagated_clock [all_clocks]
set_wire_rc -signal -layer Metal3
set_wire_rc -clock  -layer Metal3
estimate_parasitics -placement
report_check_types -max_slew -max_capacitance -violators > $::env(RUN)/violators_$::env(CORNER).rpt
