# SPDX-License-Identifier: Apache-2.0
# Diagnostic only. Use the saved database without invoking the route flow.
read_db $::env(CLOCK_ODB)
set block [ord::get_db_block]
set f [open src/mimic_repair.tcl r]
set script [read $f]
close $f
set main [string first {if {[llength [info commands read_db]]}} $script]
if {$main < 1} { error "cannot locate repair entry point" }
# Load the original procedure definitions, including the complete guard.
eval [string range $script 0 [expr {$main - 1}]]
set f [open $::env(CLOCK_LIST) r]
set clocks [split [string trim [read $f]] "\n"]
close $f
set count 0
foreach name $clocks {
    set net [$block findNet $name]
    if {$net eq "NULL" || [$net getSigType] ne "CLOCK"} { error "not a clock: $name" }
    set drivers 0
    set loads 0
    foreach pin [$net getITerms] {
        switch [$pin getIoType] {
            INPUT { incr loads }
            OUTPUT { incr drivers }
            default { error "unexpected pin on $name" }
        }
    }
    if {$drivers != 1 || $loads <= 8} { error "unexpected fanout on $name" }
    if {![catch {split_signal $net} message] ||
        $message ne "expected a routed internal signal on $name"} {
        error "unexpected guard result for $name"
    }
    if {!$count} { puts "First net: $name, [$net getSigType], $drivers driver, $loads inputs. Guard: $message" }
    incr count
}
puts "Clock nets rejected by split_signal: $count"
