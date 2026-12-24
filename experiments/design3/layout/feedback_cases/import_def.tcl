# SPDX-License-Identifier: Apache-2.0
# Only convert an existing DEF into the format used by the installed reader.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_lefs
read_def $::env(CURRENT_DEF)
set_global_vars
write_db $::env(SAVE_ODB)
