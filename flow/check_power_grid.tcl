# EXPERIMENT (branch exp/trim-lef). The flow's own power-grid check, asked
# again after the stripe step (Project.ExtendPowerStripes) has put the stripes over the macro back.
#
# LibreLane runs OpenROAD's check_power_grid inside its power-grid step, on
# the grid as pdngen leaves it: with every stripe that crosses the macro
# cut, so the macro's supply pins and the rails above it are reported as
# unconnected, and that count is what Checker.PowerGridViolations reads.
# This is the same command on the grid as it is built, one report for each
# supply net; the step that runs this script counts the entries as the flow
# does.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb

source $::env(SCRIPTS_DIR)/openroad/common/set_power_nets.tcl

foreach {net} "$::env(VDD_NETS) $::env(GND_NETS)" {
    set report_file $::env(STEP_DIR)/$net-grid-errors.rpt
    set f [open $report_file "w"]
    puts $f ""
    close $f
    if { [catch {check_power_grid -net $net -error_file $report_file} err] } {
        puts stderr "\[WARNING\] Grid check for $net failed: $err"
    }
}
