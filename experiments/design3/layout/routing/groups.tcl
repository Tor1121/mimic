# SPDX-License-Identifier: Apache-2.0
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
source $::env(STEP_DIR)/measure/seed.tcl
write_db $::env(SAVE_ODB)
write_def $::env(SAVE_DEF)
