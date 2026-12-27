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

# Share a delay cell among the selected data inputs of the same signal.
# Place it near those loads. Other branches stay directly on the source.
proc hold_branch {loads selected} {
    set pins {}
    set sx 0
    set sy 0
    foreach load $loads {
        lassign $load pin u v diode
        if {$pin in $selected} {
            if {$diode || (![string match "*/D" $pin] && ![string match "*/A_*" $pin] && ![string match "*/GATE" $pin])} {
                error "not a register data input"
            }
            lappend pins $pin
            incr sx $u
            incr sy $v
        }
    }
    set n [llength $pins]
    if {!$n} { return {} }
    if {$n > 8 || [llength $loads]-$n+1 > 8} { error "delay branch would exceed fanout" }
    return [list $pins [expr {$sx/double($n)}] [expr {$sy/double($n)}]]
}

proc only_output_ports {net} {
    foreach port [$net getBTerms] {
        if {[$port getIoType] ne "OUTPUT"} { return 0 }
    }
    return 1
}

# The wire from an input pin of the chip to its buffer. A stronger buffer may
# take the place of the old one there, but nothing is inserted before it.
proc input_wire {net} {
    set ports [$net getBTerms]
    return [expr {[llength $ports] == 1 && [[lindex $ports 0] getIoType] eq "INPUT"}]
}

proc split_signal {net} {
    set name [$net getName]
    # A net may also end at an output pin of the chip. The pin stays on the
    # source and only cells inside move to the new branch.
    if {[$net getSigType] ne "SIGNAL" || ![only_output_ports $net] ||
        [$net getWire] eq "NULL" || [$net isSpecial]} {
        error "expected a routed internal signal on $name"
    }
    set loads {}
    set drivers {}
    set renamed {}
    set hold {}
    foreach term [$net getITerms] {
        set inst [$term getInst]
        set master [[$inst getMaster] getName]
        lassign [$inst getLocation] u v
        if {![string match sg13cmos5l_* $master]} {
            # A macro is large. Measure from the pin, not from its corner.
            if {[$term getIoType] ne "INPUT"} { error "macro drives $name" }
            set box [$term getBBox]
            set u [expr {([$box xMin]+[$box xMax])/2}]
            set v [expr {([$box yMin]+[$box yMax])/2}]
        }
        switch [$term getIoType] {
            OUTPUT { lappend drivers [list $u $v] }
            INPUT {
                # The timer cannot find a name with escaped brackets. Lend
                # such a cell a plain name until its buffer is placed.
                set reported "[string map [list "\\" ""] [$inst getName]]/[[$term getMTerm] getName]"
                if {[string first "\\" [$inst getName]] >= 0} {
                    set plain "mimic_repair_[llength $renamed]"
                    lappend renamed $inst [$inst getName]
                    if {![$inst rename $plain]} { error "cannot rename a load of $name" }
                }
                set pin "[$inst getName]/[[$term getMTerm] getName]"
                if {$reported in $::env(MIMIC_HOLD_PINS)} {
                    # Only here is the cell still known. A clock gate may wait
                    # for its enable, a latch may not.
                    if {[string match "*/GATE" $pin] && $master ne "sg13cmos5l_lgcp_1"} {
                        error "not the enable of a clock gate: $reported"
                    }
                    lappend hold $pin
                }
                lappend loads [list $pin $u $v [expr {$master eq "sg13cmos5l_antennanp"}]]
            }
            default { error "bidirectional pin on $name" }
        }
    }
    if {[llength $drivers] != 1} { error "expected one driver on $name" }
    lassign [lindex $drivers 0] x y
    set delay [hold_branch $loads $hold]
    set buffer sg13cmos5l_buf_4
    if {[llength $delay]} {
        lassign $delay pins bx by
        set buffer sg13cmos5l_dlygate4sd3_1
    } else {
        lassign [choose_branch $x $y $loads] pins bx by
    }
    set location [list [expr {$bx/$::dbu}] [expr {$by/$::dbu}]]
    puts "Splitting $name at $location for $pins"
    insert_buffer -buffer_cell $buffer -load_pins $pins -location $location \
        -buffer_name bridge -net_name split
    foreach {inst old} $renamed {
        if {![$inst rename $old]} { error "cannot restore $old" }
    }
}

proc repair_signals {names sizes} {
    set targets [dict create]
    foreach name $names { dict set targets $name "" }
    foreach net [$::block getNets] {
        set name [string map [list "\\" ""] [$net getName]]
        if {[dict exists $targets $name]} { dict set targets $name $net }
    }
    set changed [dict values $targets]
    if {"" in $changed} { error "cannot match report to database" }
    if {![llength $changed] && ![llength $sizes]} { error "empty repair list" }

    # A wider cell may move, or a pin may shift on a stationary cell.
    # Rip up every signal at that cell, even when it stays on its site.
    set movable {}
    set ripup $changed
    foreach {name old new} $sizes {
        set cell [$::block findInst $name]
        if {$cell eq "NULL" || [$cell getPlacementStatus] ne "PLACED" ||
            [[$cell getMaster] getName] ne $old} { error "unexpected cell $name" }
        lappend movable $cell
        foreach pin [$cell getITerms] {
            set net [$pin getNet]
            if {$net eq "NULL"} { continue }
            if {[$net getSigType] in {POWER GROUND}} { continue }
            if {[$net getSigType] ne "SIGNAL" || [$net isSpecial] ||
                (![only_output_ports $net] && ![input_wire $net])} { error "non-internal signal at $name" }
            if {[$net getWire] ne "NULL" && $net ni $ripup} { lappend ripup $net }
        }
    }

    # Wires on all other nets must still land on their old pins. Lock the
    # placed cells for legalization and restore their exact status afterwards.
    set locked {}
    foreach cell [$::block getInsts] {
        if {[$cell getPlacementStatus] eq "PLACED" && $cell ni $movable} {
            lappend locked $cell
            $cell setPlacementStatus FIRM
        }
    }
    set flags {}
    if {$::env(GRT_ALLOW_CONGESTION)} { lappend flags -allow_congestion }
    global_route -start_incremental {*}$flags
    foreach net $changed { split_signal $net }
    foreach {name old new} $sizes {
        puts "Strengthening $name from $old to $new"
        replace_cell $name $new
    }
    detailed_placement -max_displacement [list \
        $::env(PL_MAX_DISPLACEMENT_X) $::env(PL_MAX_DISPLACEMENT_Y)]
    foreach cell $locked { $cell setPlacementStatus PLACED }
    check_placement -verbose
    foreach net $ripup {
        if {[$net getWire] ne "NULL"} { odb::dbWire_destroy [$net getWire] }
    }
    global_route -end_incremental {*}$flags -verbose
}

if {[llength [info commands read_db]]} {
    source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
    read_current_odb
    source $::env(SCRIPTS_DIR)/openroad/common/set_routing_layers.tcl
    foreach key {MIMIC_HOLD_PINS MIMIC_REPAIR_NETS MIMIC_REPAIR_SIZES} {
        if {![info exists ::env($key)]} { set ::env($key) {} }
    }
    repair_signals $::env(MIMIC_REPAIR_NETS) $::env(MIMIC_REPAIR_SIZES)
    write_views
}
