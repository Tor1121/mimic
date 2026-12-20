# Make a branch for the selected loads on a signal. The input table
# comes from this same placement's extracted setup and hold reports.
proc reserve_branch {net selected} {
    if {[$net getSigType] ne "SIGNAL" || [$net isSpecial] ||
        [llength [$net getBTerms]] || [$net getWire] eq "NULL"} {
        error "not an internal routed signal"
    }
    set rank {small short medium long pair}
    set driver 0
    set loads 0
    set pins {}
    set delay 0
    set sx 0
    set sy 0
    foreach t [$net getITerms] {
        if {[$t getIoType] eq "OUTPUT"} { incr driver; continue }
        if {[$t getIoType] ne "INPUT"} { error "unexpected bidirectional terminal" }
        incr loads
        set label "[[$t getInst] getName]/[[$t getMTerm] getName]"
        set key [string map [list "\\" ""] $label]
        if {![dict exists $selected $key]} { continue }
        set pin [sta::find_pin $label]
        if {$pin eq "NULL" || $pin eq "" ||
            [string map [list "\\" ""] [get_full_name $pin]] ne $key} {
            error "could not resolve $key"
        }
        set code [lsearch -exact $rank [dict get $selected $key]]
        if {$code < 0} { error "unknown delay for $key" }
        set delay [expr {max($code,$delay)}]
        lassign [$t getAvgXY] ok x y
        if {!$ok} { error "missing coordinates for $key" }
        incr sx $x
        incr sy $y
        lappend pins $pin
    }
    set n [llength $pins]
    if {!$n || $n > 8 || $loads-$n+1 > 8 || $driver != 1} {
        error "unexpected fanout or driver count"
    }
    set loc [list [expr {$sx/double($n*$::dbu)}] [expr {$sy/double($n*$::dbu)}]]
    set kind [lindex $rank $delay]
    set options [dict create small buf_2 short dlygate4sd1_1 medium dlygate4sd2_1 \
        long dlygate4sd3_1 pair {dlygate4sd2_1 dlygate4sd3_1}]
    foreach type [dict get $options $kind] {
        insert_buffer -buffer_cell sg13cmos5l_$type -load_pins $pins -location $loc \
            -buffer_name reserve -net_name branch
    }
    puts "Hold reserve: $kind on $n loads"
    return $n
}

proc reserve {filename} {
    set stream [open $filename r]
    set selected {}
    while {[gets $stream row] >= 0} {
        lassign $row pin choice
        if {[dict exists $selected $pin]} { error "duplicate pin" }
        dict set selected $pin $choice
    }
    close $stream
    remove_fillers
    set signals {}
    set locked {}
    foreach cell [$::block getInsts] {
        if {[$cell getPlacementStatus] eq "PLACED"} {
            $cell setPlacementStatus FIRM
            lappend locked $cell
        }
        set name [string map [list "\\" ""] [$cell getName]]
        foreach term [$cell getITerms] {
            set id "$name/[[$term getMTerm] getName]"
            if {![dict exists $selected $id]} { continue }
            set net [$term getNet]
            if {$net eq "NULL"} { error "open pin $id" }
            dict set signals [$net getName] $net
        }
    }
    set flags {}
    if {$::env(GRT_ALLOW_CONGESTION)} { lappend flags -allow_congestion }
    global_route -start_incremental {*}$flags
    set count 0
    foreach name [lsort [dict keys $signals]] {
        incr count [reserve_branch [dict get $signals $name] $selected]
    }
    if {!$count || $count != [dict size $selected]} { error "missing hold target" }
    detailed_placement -max_displacement [list \
        $::env(PL_MAX_DISPLACEMENT_X) $::env(PL_MAX_DISPLACEMENT_Y)]
    foreach cell $locked { $cell setPlacementStatus PLACED }
    check_placement -verbose
    foreach net [dict values $signals] {
        if {[$net getWire] ne "NULL"} { odb::dbWire_destroy [$net getWire] }
    }
    global_route -end_incremental {*}$flags -verbose
}

if {[llength [info commands read_db]]} {
    set table [file join [file dirname [info script]] reserve-pins.txt]
    source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
    read_current_odb
    source $::env(SCRIPTS_DIR)/openroad/common/set_routing_layers.tcl
    reserve $table
    write_views
}
