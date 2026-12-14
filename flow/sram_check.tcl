# Both checks read the placed design with read_db. Give just this OpenROAD
# process a second library, with the same cell and pin names as the first.
proc use_check_master {command code result op} {
    if {$code != 0} { return }
    set inst [[ord::get_db_block] findInst $::env(MIMIC_INSTANCE)]
    set original [$inst getMaster]
    read_lef -library $::env(MIMIC_CHECK_LEF)
    set lib [[ord::get_db] findLib mimic_check]
    set copy [$lib findMaster [$original getName]]
    if {$copy eq "NULL" || $copy eq $original || ![$inst swapMaster $copy]} {
        error "Could not put the SRAM on its check master"
    }
    set ::restore_sram [list $inst $original]
    puts "Using the SRAM check master for [$inst getName]"
}

trace add execution read_db leave use_check_master
try {
    source $::env(_MIMIC_REPORT)
    if {![info exists ::restore_sram]} { error "The check did not read the SRAM" }
} finally {
    trace remove execution read_db leave use_check_master
    if {[info exists ::restore_sram]} {
        lassign $::restore_sram inst original
        if {![$inst swapMaster $original] || [$inst getMaster] ne $original} {
            error "Could not restore the SRAM master"
        }
        puts "Restored the foundry master for [$inst getName]"
    }
}
