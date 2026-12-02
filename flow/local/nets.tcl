# Dump every net of a placed run with the extent of the cells it connects:
#   RUN=flow/local/<run> openroad -exit flow/local/nets.tcl
set ref $::env(PDK_REF)
read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef
read_lef $ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef
read_def $::env(RUN)/placed.def
set f [open $::env(RUN)/nets.txt w]
foreach net [[ord::get_db_block] getNets] {
    set xs {}; set ys {}
    foreach it [$net getITerms] {
        set bb [[$it getInst] getBBox]
        lappend xs [$bb xMin]; lappend ys [$bb yMin]
    }
    if {[llength $xs] < 2} continue
    puts $f "[tcl::mathfunc::min {*}$xs] [tcl::mathfunc::max {*}$xs] [tcl::mathfunc::min {*}$ys] [tcl::mathfunc::max {*}$ys] [llength $xs] [$net getName]"
}
close $f
