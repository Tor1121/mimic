# The FPGA wrapper, simulated (cocotb with Icarus Verilog): the chip's
# Verilog inside de10_mimic.v, a stand-in for the PLL, and the scripts a
# Pico would run (sw/board/selftest.py, usb_demo.py) talking to it through
# the header pins of flow/fpga/de10_standard/README.md.
#
#   make            every test (about twenty minutes)
#   make COCOTB_TEST_FILTER=selftest
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT = $(CURDIR)/../../../..
SRC_DIR = $(ROOT)/src
PROJECT_SOURCES = tt_um_tor1121_mimic.v mimic_spi.v mimic_core.v mimic_sm.v mimic_fifo.v mimic_cfg.v mimic_seq.v mimic_crc.v mimic_mrx.v mimic_store.v

SIM_BUILD = sim_build
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))
VERILOG_SOURCES += $(CURDIR)/../de10_mimic.v $(CURDIR)/altera_pll_sim.v $(CURDIR)/tb.v
COMPILE_ARGS += -I$(SRC_DIR)
TOPLEVEL = tb
COCOTB_TEST_MODULES = test_wrapper
export PYTHONPATH := $(ROOT)/sw:$(ROOT)/sw/board:$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim
