# Lockstep verification: RTL vs the Python reference model, every clock.
#   make                 run all lockstep tests
#   make SEEDS=50 CYCLES=20000    longer random run
#   make DUMP=1          also write tb_core.fst
#   make STORAGE=latch   host-written state in the IHP latch cell, as on the
#                        chip (needs PDK_CELLS, the directory of the cell
#                        library's Verilog models); default is flip-flops
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT := $(abspath $(CURDIR)/../..)
# SRC: where the chip's Verilog is (verif/mutation points this at a copy with a fault planted)
SRC ?= $(ROOT)/src
VERILOG_SOURCES := $(CURDIR)/tb_core.v $(SRC)/mimic_core.v $(SRC)/mimic_sm.v $(SRC)/mimic_fifo.v $(SRC)/mimic_cfg.v $(SRC)/mimic_seq.v $(SRC)/mimic_crc.v $(SRC)/mimic_mrx.v $(SRC)/mimic_store.v
COMPILE_ARGS += -I$(SRC) -g2005
ifeq ($(DUMP),1)
COMPILE_ARGS += -DDUMP
WAVES = 1
endif
ifeq ($(STORAGE),latch)
COMPILE_ARGS += -DLS_LATCH=1 -DMIMIC_IHP_CELLS -DFUNCTIONAL
VERILOG_SOURCES += $(wildcard $(PDK_CELLS)/sg13cmos5l_udp.v) $(PDK_CELLS)/sg13cmos5l_stdcell.v
SIM_BUILD = sim_build_latch
endif
TOPLEVEL := tb_core
COCOTB_TEST_MODULES := test_lockstep,test_isa_encodings,test_watchdog_pin,address_and_frame,mrx48,mrx_track,two_matches,dual_crc,store_banks,order_lockstep,output_lockstep,measured_lockstep,feature_pairs,divider_zero
MODULE := $(COCOTB_TEST_MODULES)
export PYTHONPATH := $(ROOT)/sw:$(CURDIR):$(PYTHONPATH)
export SEEDS ?= 20
export CYCLES ?= 4000
include $(shell cocotb-config --makefiles)/Makefile.sim
