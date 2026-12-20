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
        # Reports omit Verilog escapes. Keep the original OpenDB pin
        # name for insert_buffer and compare only the normalized spelling.
        set label [string map [list "\\" ""] $pin]
        if {$label in $selected} {
            if {$diode || ![regexp {(/D|/GATE|^hold[0-9]+/A)$} $label]} {
                error "not a data or enable input"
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

# Some load names contain escaped indices. The pin-list parser in
# insert_buffer escapes them again. Resolve each name once, then pass
# the pin objects. Check the returned names before moving any load.
proc load_pin_objects {pins} {
    set objects {}
    foreach name $pins {
        set pin [sta::find_pin $name]
        if {$pin eq "NULL" || $pin eq ""} { error "no pin for $name" }
        set unescape [list "\\" ""]
        if {[string map $unescape [get_full_name $pin]] ne [string map $unescape $name]} {
            error "pin lookup changed $name"
        }
        lappend objects $pin
    }
    return $objects
}

# Only the location of a functional input is useful for a buffer.
# The macro origin can be hundreds of micrometres from that input.
proc memory_load {master port term} {
    if {![regexp {^RM_IHPSG13_1P_1024x(16|32)_c2_bm_bist$} $master -> width] ||
        [$term getIoType] ne "INPUT" || [$term getSigType] ne "SIGNAL"} {
        error "unexpected macro terminal"
    }
    if {[regexp {^A_(ADDR|DIN)\[([0-9]+)\]$} $port -> bus index]} {
        if {$index >= ($bus eq "ADDR" ? 10 : $width)} { error "pin out of range" }
    } elseif {$port ni {A_REN A_WEN A_MEN}} {
        error "unexpected memory pin"
    }
    lassign [$term getAvgXY] found x y
    if {!$found} { error "missing memory pin location" }
    return [list $x $y]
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
        if {[string match sg13cmos5l_* $master]} {
            lassign [$inst getLocation] u v
        } else {
            lassign [memory_load $master [[$term getMTerm] getName] $term] u v
        }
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
    set delay [hold_branch $loads $::env(MIMIC_HOLD_PINS)]
    set buffer sg13cmos5l_buf_4
    if {[llength $delay]} {
        lassign $delay pins bx by
        set buffer sg13cmos5l_dlygate4sd3_1
    } else {
        lassign [choose_branch $x $y $loads] pins bx by
    }
    set location [list [expr {$bx/$::dbu}] [expr {$by/$::dbu}]]
    puts "Splitting $name at $location for $pins"
    insert_buffer -buffer_cell $buffer -load_pins [load_pin_objects $pins] -location $location \
        -buffer_name bridge -net_name split
}

# Project the inverter onto the rectangle between its two buffers.
# Every location in that rectangle gives the shortest Manhattan path.
# Leave small detours alone. Moving a gate can slow its other receivers.
proc land_inverter {source old target dbu} {
    set move 0
    set result {}
    foreach a $source b $old c $target {
        set p [expr {min(max($a,$c),max(min($a,$c),$b))}]
        incr move [expr {abs($b-$p)}]
        lappend result $p
    }
    if {$move < 400*$dbu} { return {} }
    return $result
}

# Look only at cells whose wires are already being redone for timing.
# Require one unambiguous buffer on each side. Ignore unrelated loads.
proc shorten_turn {cell movable} {
    if {![string match sg13cmos5l_inv_* [[$cell getMaster] getName]]} { return }
    foreach {port direction} {A OUTPUT Y INPUT} {
        set net [[$cell findITerm $port] getNet]
        if {$net eq "NULL" || [$net getSigType] ne "SIGNAL"} { return }
        set buffers {}
        foreach term [$net getITerms] {
            if {[$term getIoType] ne $direction} { continue }
            set other [$term getInst]
            if {$other in $movable && [string match sg13cmos5l_buf_* [[$other getMaster] getName]]} {
                lappend buffers $other
            }
        }
        if {[llength $buffers] != 1} { return }
        set location($port) [[lindex $buffers 0] getLocation]
    }
    set old [$cell getLocation]
    set new [land_inverter $location(A) $old $location(Y) $::dbu]
    if {[llength $new]} {
        puts "Shorten turn at [$cell getName] from $old to $new between $location(A) and $location(Y)"
        $cell setLocation {*}$new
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
                [llength [$net getBTerms]]} { error "non-internal signal at $name" }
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
    foreach cell $movable { shorten_turn $cell $movable }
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
