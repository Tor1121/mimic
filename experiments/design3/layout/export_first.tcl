# SPDX-License-Identifier: Apache-2.0
# Reopen a copy of drt-run-0, before antenna repair. Do not route it again.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
set wires [dict create]
foreach net [[ord::get_db_block] getNets] {
    if {[$net getWire] ne "NULL"} { dict incr wires [$net getSigType] }
}
foreach type {CLOCK SIGNAL} {
    if {![dict exists $wires $type] || [dict get $wires $type] <= 0} {
        error "no detailed wires for $type"
    }
    puts "First pass $type wires [dict get $wires $type]"
}
write_views
