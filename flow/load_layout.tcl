# Make a database from the final DEF and the original LEF files.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_lefs
read_def $::env(CURRENT_DEF)
write_db $::env(SAVE_ODB)
