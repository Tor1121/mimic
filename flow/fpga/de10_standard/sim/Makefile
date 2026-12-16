# The FPGA wrapper, simulated (cocotb with Icarus Verilog): the chip's
# Verilog inside de10_mimic.v, a stand-in for the PLL, and the scripts a
# Pico would run (sw/board/selftest.py, usb_demo.py) talking to it through
# the header pins of flow/fpga/de10_standard/README.md.
#
#   make            original tests at 24 MHz, then the 48 MHz session
#   make sim COCOTB_TEST_FILTER=selftest
#   make bench48
.PHONY: all bench48
all: sim bench48

# Keep the original tests and their SPI and cable timings at 24 MHz.
bench48:
	$(MAKE) sim BENCH48=1 SIM_BUILD=sim_build/48 COCOTB_RESULTS_FILE=sim_build/48/results.xml
	python3 -m cocotb_tools.check_results sim_build/48/results.xml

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
ifdef BENCH48
COMPILE_ARGS += -DMIMIC_48MHZ=1
COCOTB_TEST_MODULES = test_session
else
COCOTB_TEST_MODULES = test_wrapper
endif
export PYTHONPATH := $(ROOT)/sw:$(ROOT)/sw/board:$(ROOT)/sw/tests:$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim
