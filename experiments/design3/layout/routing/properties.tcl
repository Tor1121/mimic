# SPDX-License-Identifier: Apache-2.0
# Print OpenSTA properties, independently of the headings in clock.rpt.
puts "Routing query: [grt::have_routes] [est::check_corner_wire_cap]"
foreach c [all_clocks] {
    puts "Clock query: [get_property $c full_name] [get_property $c is_virtual] [get_property $c is_propagated]"
}
puts "Worst electrical limits"
report_check_types -max_slew -max_capacitance -max_fanout -digits 6 -no_line_splits -corner $corner_name
puts "End electrical limits"
