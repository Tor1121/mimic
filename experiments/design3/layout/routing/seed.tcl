# SPDX-License-Identifier: Apache-2.0
# Supply a position hint for each unplaced standard cell. Do not fence
# or fix any cell. Reject a missing, repeated or already placed instance.
proc mimic_seed {filename} {
    set block [ord::get_db_block]
    set input [open $filename r]
    set count 0
    while {[gets $input line] >= 0} {
        lassign [split $line " "] name x y
        set inst [$block findInst $name]
        if {$inst eq "NULL" || [$inst isFixed] || [$inst isPlaced]} {
            error "Unexpected movable cell $name"
        }
        $inst setLocation $x $y
        $inst setPlacementStatus PLACED
        if {[$inst isFixed] || ![$inst isPlaced]} {error "Wrong status on $name"}
        incr count
    }
    close $input
    if {$count != 31552 || [llength [$block getInsts]] != $count+1} {
        error "Seed did not cover every movable cell"
    }
    set ram [$block findInst u_core.u_store.u_sram]
    if {![$ram isFixed] || [$ram getLocation] ne "3360 3780"} {
        error "Unexpected SRAM placement"
    }
    puts "Mimic placed $count movable seeds with one fixed SRAM"
}
mimic_seed [file join [file dirname [info script]] .. seed.txt]
