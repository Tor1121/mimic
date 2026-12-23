# SPDX-License-Identifier: Apache-2.0
# Read only. The caller loads choose_branch unmodified from the staged planner.
# A global database has no detailed wires. Do not call split_signal here.
set block [ord::get_db_block]
array set seen {SIGNAL 0 CLOCK 0}
array set most {SIGNAL 0 CLOCK 0}
foreach net [$block getNets] {
    set type [$net getSigType]
    if {$type in {POWER GROUND}} { continue }
    if {![info exists seen($type)]} { error "unexpected signal type $type" }
    incr seen($type)
    set terms [$net getITerms]
    set count 0
    foreach term $terms {
        if {[$term getIoType] eq "INPUT"} { incr count }
    }
    if {$count > $most($type)} { set most($type) $count }
    if {$count <= 8} { continue }
    set name [$net getName]
    puts "Excess $type $name $count"
    if {$type ne "SIGNAL" || [$net isSpecial] || [llength [$net getBTerms]]} {
        error "unresolved clock, special net or port on $name"
    }
    set drivers {}
    set loads {}
    foreach term $terms {
        set inst [$term getInst]
        set master [[$inst getMaster] getName]
        if {![string match sg13cmos5l_* $master]} { error "unexpected macro on $name" }
        set pin "[$inst getName]/[[$term getMTerm] getName]"
        lassign [$inst getLocation] u v
        set kind [$term getIoType]
        puts "Terminal $name $kind $pin $master $u $v"
        switch -- $kind {
            OUTPUT { lappend drivers [list $u $v] }
            INPUT { lappend loads [list $pin $u $v [expr {$master eq "sg13cmos5l_antennanp"}]] }
            default { error "unexpected pin type on $name" }
        }
    }
    if {[llength $drivers] != 1} { error "expected a single driver on $name" }
    lassign [lindex $drivers 0] x y
    lassign [choose_branch $x $y $loads] pins bx by
    set new [llength $pins]
    set kept [expr {$count-$new+1}]
    if {$new > 8 || $kept > 8} { error "proposal exceeds fanout on $name" }
    puts "Proposed $name $kept $new $bx $by $pins"
}
foreach type {CLOCK SIGNAL} {
    puts "Summary $type $seen($type) $most($type)"
}
exit
