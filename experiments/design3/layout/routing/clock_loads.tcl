# SPDX-License-Identifier: Apache-2.0
# Called after read_db with the pinned split_signal definition, no edits.
set block [ord::get_db_block]
set sample ""
foreach n [$block getNets] {
 if {[$n getSigType] ne "CLOCK"} { continue }
 set input 0
 set outputs {}
 set diodes 0
 foreach term [$n getITerms] {
   if {[$term getIoType] eq "INPUT"} {
     incr input
     if {[[[$term getInst] getMaster] getName] eq "sg13cmos5l_antennanp"} { incr diodes }
   }
   if {[$term getIoType] eq "OUTPUT"} {
     lappend outputs "[[$term getInst] getName]/[[$term getMTerm] getName]"
   }
 }
 puts "Clock [$n getName] $input $diodes [llength [$n getBTerms]] [llength $outputs] $outputs"
 if {$input>8 && $sample eq ""} {set sample $n}
}
if {$sample ne ""} {
 if {[$sample getSigType] ne "CLOCK"} {error "Unsafe diagnostic"}
 set code [catch {split_signal $sample} why]
 puts "Control $code $why"
 if {$code!=1 || $why ne "expected a routed internal signal on [$sample getName]"} {error "Unexpected split predicate"}
}
exit
