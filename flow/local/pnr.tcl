# Local place-and-global-route of the Yosys netlist, for congestion studies.
# Not the sign-off flow (that is LibreLane through the Tiny Tapeout action);
# this answers "where is the routing congested and why" in minutes.
#
#   NETLIST=flow/reports/chip_gl.v DENSITY=0.50 ADJ=0.30 OUT=flow/local/run \
#       openroad -exit flow/local/pnr.tcl
set ref      $::env(PDK_REF)
set netlist  $::env(NETLIST)
set density  $::env(DENSITY)
set adj      $::env(ADJ)
set out      $::env(OUT)
set repair   [expr {[info exists ::env(REPAIR)] ? $::env(REPAIR) : 1}]
file mkdir $out

read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef
read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef
read_liberty $ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
read_verilog $netlist
link_design tt_um_tor1121_mimic
read_def -floorplan_initialize $::env(TEMPLATE)

create_clock -name clk -period 40 [get_ports clk]
set_routing_layers -signal Metal2-Metal4 -clock Metal2-Metal4
set_global_routing_layer_adjustment Metal2-Metal4 $adj
set_wire_rc -signal -layer Metal3
set_wire_rc -clock  -layer Metal3

global_placement -density $density -routability_driven -pad_left 0 -pad_right 0
if {$repair} {
    estimate_parasitics -placement
    repair_design
}
detailed_placement
if {$repair} {
    clock_tree_synthesis -buf_list {sg13cmos5l_buf_8 sg13cmos5l_buf_4 sg13cmos5l_buf_2} -root_buf sg13cmos5l_buf_16
    set_propagated_clock [all_clocks]
    estimate_parasitics -placement
    set_clock_uncertainty 0.25 [all_clocks]
    repair_timing -hold -hold_margin 0.03
    detailed_placement
}
report_design_area
global_route -congestion_iterations 50 -verbose -allow_congestion \
    -congestion_report_file $out/congestion.rpt
write_def $out/placed.def

# Which part of the design sits where: one line per instance with its
# position and the name of a net it drives (instance names are anonymous
# after synthesis, net names keep the hierarchy).
set f [open $out/instances.txt w]
foreach inst [[ord::get_db_block] getInsts] {
    set bb [$inst getBBox]
    set name ""
    foreach it [$inst getITerms] {
        if {[$it isOutputSignal] && [$it getNet] ne "NULL"} { set name [[$it getNet] getName]; break }
    }
    puts $f "[$bb xMin] [$bb yMin] [[$inst getMaster] getName] $name"
}
close $f
