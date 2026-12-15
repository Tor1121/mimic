# Each load record holds its pin, location in database units and diode flag.
# Anchor each new branch at a receiver. The farthest pins can all be diodes.
proc choose_branch {x y loads} {
    set n [llength $loads]
    if {$n > 15} { error "need more than one buffer for $n loads" }
    set far -1
    foreach load $loads {
        lassign $load pin u v diode
        set d [expr {abs($x-$u) + abs($y-$v)}]
        if {!$diode && $d > $far} {
            set far $d
            set anchor $pin
            set ax $u
            set ay $v
        }
    }
    if {$far < 0} { error "branch has no functional receiver" }
    set group {}
    if {$n > 8} {
        # Leave space for the new buffer input on the original net.
        set ranked {}
        foreach load $loads {
            lassign $load pin u v
            set d [expr {abs($u-$ax) + abs($v-$ay)}]
            if {$pin eq $anchor} { set d -1 }
            lappend ranked [list $d $load]
        }
        foreach pair [lsort -integer -index 0 $ranked] {
            lappend group [lindex $pair 1]
            if {2*[llength $group] >= $n} { break }
        }
        # Favour the far end when both nets have to reach the cluster.
        set weight 3
    } else {
        # Keep local loads off the long branch. Aim for its midpoint.
        foreach load $loads {
            lassign $load pin u v
            if {2*(abs($x-$u) + abs($y-$v)) >= $far} { lappend group $load }
        }
        set weight 1
    }
    set pins {}
    set sx 0
    set sy 0
    foreach load $group {
        lassign $load pin u v
        lappend pins $pin
        incr sx $u
        incr sy $v
    }
    set count [llength $pins]
    set bx [expr {($x + $weight*$sx/$count)/double(1+$weight)}]
    set by [expr {($y + $weight*$sy/$count)/double(1+$weight)}]
    return [list $pins $bx $by]
}

proc split_signal {net} {
    set name [$net getName]
    if {[$net getSigType] ne "SIGNAL" || [llength [$net getBTerms]] ||
        [$net getWire] eq "NULL" || [$net isSpecial]} {
        error "expected a routed internal signal on $name"
    }
    set loads {}
    set drivers {}
    foreach term [$net getITerms] {
        set inst [$term getInst]
        set master [[$inst getMaster] getName]
        if {![string match sg13cmos5l_* $master]} { error "macro on $name" }
        lassign [$inst getLocation] u v
        switch [$term getIoType] {
            OUTPUT { lappend drivers [list $u $v] }
            INPUT {
                set pin "[$inst getName]/[[$term getMTerm] getName]"
                lappend loads [list $pin $u $v [expr {$master eq "sg13cmos5l_antennanp"}]]
            }
            default { error "bidirectional pin on $name" }
        }
    }
    if {[llength $drivers] != 1} { error "expected one driver on $name" }
    lassign [lindex $drivers 0] x y
    lassign [choose_branch $x $y $loads] pins bx by
    set location [list [expr {$bx/$::dbu}] [expr {$by/$::dbu}]]
    puts "Splitting $name at $location for $pins"
    insert_buffer -buffer_cell sg13cmos5l_buf_4 -load_pins $pins -location $location \
        -buffer_name bridge -net_name split
}

proc repair_signals {names} {
    set targets [dict create]
    foreach name $names { dict set targets $name "" }
    foreach net [$::block getNets] {
        set name [string map [list "\\" ""] [$net getName]]
        if {[dict exists $targets $name]} { dict set targets $name $net }
    }
    set changed [dict values $targets]
    if {"" in $changed} { error "cannot match report to database" }
    if {![llength $changed]} { error "empty repair list" }

    # Wires on all other nets must still land on their old pins. Lock the
    # placed cells for legalization and restore their exact status afterwards.
    set locked {}
    foreach cell [$::block getInsts] {
        if {[$cell getPlacementStatus] eq "PLACED"} {
            lappend locked $cell
            $cell setPlacementStatus FIRM
        }
    }
    set flags {}
    if {$::env(GRT_ALLOW_CONGESTION)} { lappend flags -allow_congestion }
    global_route -start_incremental {*}$flags
    foreach net $changed { split_signal $net }
    detailed_placement -max_displacement [list \
        $::env(PL_MAX_DISPLACEMENT_X) $::env(PL_MAX_DISPLACEMENT_Y)]
    foreach cell $locked { $cell setPlacementStatus PLACED }
    check_placement -verbose
    foreach net $changed { odb::dbWire_destroy [$net getWire] }
    global_route -end_incremental {*}$flags -verbose
}

if {[llength [info commands read_db]]} {
    source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
    read_current_odb
    source $::env(SCRIPTS_DIR)/openroad/common/set_routing_layers.tcl
    repair_signals $::env(MIMIC_REPAIR_NETS)
    write_views
}
