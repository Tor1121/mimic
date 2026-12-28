# Whole-chip tests through the pins (cocotb). Tiny Tapeout's CI runs this for
# RTL and, with GATES=yes, for the gate-level netlist.
SIM ?= icarus
FST ?= -fst
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(PWD)/../src
PROJECT_SOURCES = tt_um_tor1121_mimic.v mimic_spi.v mimic_core.v mimic_sm.v mimic_fifo.v mimic_cfg.v mimic_seq.v mimic_crc.v mimic_mrx.v mimic_store.v

ifneq ($(GATES),yes)

SIM_BUILD        = sim_build/rtl
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))
# MACRO_ARGS: to simulate the Verilog with the process's own model of the
# memory macro in place of the array, which starts at zero where the real
# memory starts with anything:
#   make MACRO_ARGS="-DMIMIC_SRAM_MACRO <pdk>/RM_IHPSG13_1P_core_behavioral_bm_bist.v <pdk>/RM_IHPSG13_1P_1024x32_c2_bm_bist.v"
COMPILE_ARGS    += $(MACRO_ARGS)

else

SIM_BUILD        = sim_build/gl
COMPILE_ARGS    += -DGL_TEST
COMPILE_ARGS    += -DFUNCTIONAL
COMPILE_ARGS    += -DSIM
PDK ?= ihp-sg13cmos5l
PDK_CELL_PREFIX = $(patsubst ihp-%,%,$(PDK))
PDK_LIBS_REF = $(PDK_ROOT)/$(PDK)/libs.ref
VERILOG_SOURCES += $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_io/verilog/$(PDK_CELL_PREFIX)_io.v
VERILOG_SOURCES += $(wildcard $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_udp.v)
VERILOG_SOURCES += $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_stdcell.v
# The memory macro's own model from the process (the netlist names the macro
# when the store is built with it; a netlist without it does not mind).
VERILOG_SOURCES += $(wildcard $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_sram/verilog/RM_IHPSG13_1P_core_behavioral_bm_bist.v)
VERILOG_SOURCES += $(wildcard $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_sram/verilog/RM_IHPSG13_1P_*x32_c2_bm_bist.v)
VERILOG_SOURCES += $(PWD)/gate_level_netlist.v

endif

COMPILE_ARGS += -I$(SRC_DIR)
VERILOG_SOURCES += $(PWD)/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = test,test_store_chip,filter_frames,test_experiment,combined_pins,match_pins,mrx48_pins,mrx_track_pins,page_pins,dual_crc_pins,store_banks,host_reads
export PYTHONPATH := $(PWD)/../sw:$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim
