# Dump connectivity of a placed run: one line per instance,
#   <output net> <x> <y> <master> : <input nets...>
set ref $::env(PDK_REF)
read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef
read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef
read_def $::env(RUN)/placed.def
set f [open $::env(RUN)/conn.txt w]
foreach inst [[ord::get_db_block] getInsts] {
    set o ""; set ins {}
    foreach it [$inst getITerms] {
        set n [$it getNet]
        if {$n eq "NULL"} continue
        if {[$it isOutputSignal]} { set o [$n getName] } elseif {[$it isInputSignal]} { lappend ins [$n getName] }
    }
    set bb [$inst getBBox]
    puts $f "$o [$bb xMin] [$bb yMin] [[$inst getMaster] getName] : $ins"
}
close $f
