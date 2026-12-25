# Slow input paths for build 50136308829 and candidate-A. Both layouts
# use the settings below from resolved.json and the same base.sdc.
set ref $::env(REF)
read_liberty $ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_slow_1p08V_125C.lib
read_liberty $ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x32_c2_bm_bist_slow_1p08V_125C.lib
read_verilog $::env(NL)
link_design tt_um_tor1121_mimic
read_spef [glob $::env(SUB)/*.spef]
foreach {key value} {
    CLOCK_PORT clk CLOCK_PERIOD 20.833333 IO_DELAY_CONSTRAINT 20
    SYNTH_DRIVING_CELL sg13cmos5l_buf_4/X MAX_FANOUT_CONSTRAINT 10
    OUTPUT_CAP_LOAD 6 CLOCK_UNCERTAINTY_CONSTRAINT 0.25
    CLOCK_TRANSITION_CONSTRAINT 0.15 TIME_DERATING_CONSTRAINT 5
} {
    set ::env($key) $value
}
unset -nocomplain ::env(SYNTH_CLK_DRIVING_CELL) ::env(OPENLANE_SDC_IDEAL_CLOCKS)
source $::env(BASE_SDC)

# Keep the same clock, driving cell, derating, load and uncertainty in
# the counterfactual. Match both ends to the non-inverted input setting.
foreach phase {signoff zero} {
    if {$phase eq "zero"} {
        set_input_delay 0 -clock clk [get_ports uio_in*]
    }
    foreach bit {2 3 4 5} {
        # Instance numbers change when the layout changes.
        set net [get_nets [format {u_core.sync0[%d]} $bit]]
        set driver [get_pins -of_objects $net -filter "direction == output"]
        if {[llength $driver] != 1} { error "missing or ambiguous sync0 driver for bit $bit" }
        set cell [get_full_name [get_cells -of_objects $driver]]
        set port [get_ports [format {uio_in[%d]} $bit]]
        set endpoint [get_pins $cell/D]
        if {[llength $port] != 1 || [llength $endpoint] != 1} {
            error "wrong routed design"
        }
        foreach edge {rise fall} {
            foreach mode {min max} {
                puts "PHASE $phase BIT $bit $edge $mode"
                report_checks -${edge}_from $port -${edge}_to $endpoint \
                    -path_delay $mode -format full_clock_expanded -digits 5
            }
        }
    }
}
