# The original longest path can disappear after just one change. Find its
# replacement in the timing graph, using the same delays on the wires.
proc worst_path {} {
    set paths [find_timing_paths -path_delay max -group_path_count 1 -sort_by_slack]
    if {![llength $paths]} { error "no setup paths" }
    return [lindex $paths 0]
}

# Consider the worst slew first, and only internal data gates. A pin
# object from a path may become invalid when its cell is replaced, so
# return the names and look up the pin again after each trial.
proc slow_outputs {path tried} {
    set gates {}
    foreach point [get_property $path points] {
        set obj [get_property $point pin]
        set pin [get_property $obj full_name]
        if {![regexp {^(_[0-9]+_|(place|wire|max_cap|max_slew|input)[0-9]+)/[XY]$} $pin -> name]} {
            continue
        }
        if {$name in $tried} { continue }
        set old [get_property [get_cells $name] ref_name]
        if {![regexp {^(sg13cmos5l_(buf|inv|mux[24]|[ao][0-9]+[oa]i?|n?(and|or)[2-4]b?|xn?or2))_(1|2|4|8)$} $old -> base _ _ drive]} {
            continue
        }
        set new ${base}_[expr {2*$drive}]
        if {![llength [get_lib_cells -quiet */$new]]} { continue }
        set rise [get_property $obj slew_max_rise]
        set fall [get_property $obj slew_max_fall]
        lappend gates [list [expr {max($rise,$fall)}] $pin $name $old $new]
    }
    return [lsort -decreasing -real -index 0 $gates]
}

proc follow_paths {tried} {
    set worst [get_property [worst_path] slack]
    # 0.5 ns is what a layout needs before it is considered.
    if {$worst >= 0.5} { return }
    # Stop at the trial limit or with margin for legalization and routing.
    for {set i 0} {$i < 16 && $worst < 0.65} {incr i} {
        set changed 0
        foreach gate [slow_outputs [worst_path] $tried] {
            lassign $gate slew pin name old new
            lappend tried $name
            set before [get_property [get_pins $pin] slack_max]
            replace_cell $name $new
            set now [get_property [worst_path] slack]
            set after [get_property [get_pins $pin] slack_max]
            # A competing path can hide a gain through this gate. Keep
            # that gain if the global slack holds to within 0.2 ps.
            if {$now >= $worst-0.0002 && ($now-$worst >= 0.035 || $after-$before >= 0.08)} {
                puts "Follow $name $old $new"
                set worst $now
                set changed 1
                break
            }
            replace_cell $name $old
        }
        if {!$changed} { break }
    }
}
