# SPDX-License-Identifier: Apache-2.0
# The extension just updated the database. No other LEF is read.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
source $::env(SCRIPTS_DIR)/openroad/common/set_power_nets.tcl
foreach net [concat $::env(VDD_NETS) $::env(GND_NETS)] {
    set report_file [file join $::env(STEP_DIR) "$net-grid-errors.rpt"]
    close [open $report_file w]
    check_power_grid -net $net -error_file $report_file
    puts "Mimic.CheckPowerGrid finished $net"
}
