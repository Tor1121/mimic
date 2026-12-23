# LibreLane sources this once per corner in the provisional timing step.
# The planner in strength.py repeats that step's setup, so it needs the
# units, the corner, the libraries and the constraints. LibreLane 3.1.0rc1
# logged all of them. 3.1.0.dev4 logs only the corner.
puts "+ set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um"
set mimic_libs $::env(_CURRENT_CORNER_LIBS)
if {[info exists ::env(EXTRA_LIBS)]} { lappend mimic_libs {*}$::env(EXTRA_LIBS) }
foreach lib $mimic_libs {
    puts "+ read_liberty -corner $::env(_CURRENT_CORNER_NAME) $lib"
}
puts "%OL_CREATE_REPORT resolved.sdc"
write_sdc /dev/stdout
puts "%OL_END_REPORT"
