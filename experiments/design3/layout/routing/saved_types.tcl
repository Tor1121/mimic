# SPDX-License-Identifier: Apache-2.0
# Read physical net types and all the loads of each net, including antenna cells.
foreach net [[ord::get_db_block] getNets] {
    set type [$net getSigType]
    if {$type in {POWER GROUND}} {continue}
    if {$type ni {CLOCK SIGNAL}} {error "Unexpected type $type"}
    set loads 0
    set diodes 0
    foreach term [$net getITerms] {
        if {[$term getIoType] eq "INPUT"} {
            incr loads
            if {[[[$term getInst] getMaster] getName] eq "sg13cmos5l_antennanp"} {incr diodes}
        }
    }
    puts $out "$type\t[$net getName]\t$loads\t$diodes"
}
close $out
