# SPDX-License-Identifier: Apache-2.0
# The board's file with the chip's Verilog in it, tried through the header's pins.
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT = $(CURDIR)/../../../../..
VERILOG_SOURCES = $(wildcard $(ROOT)/src/mimic_*.v) $(ROOT)/src/tt_um_tor1121_mimic.v \
	$(CURDIR)/../net_keyboard.v $(CURDIR)/../../sim/altera_pll_sim.v $(CURDIR)/board.v
COMPILE_ARGS += -I$(ROOT)/src
TOPLEVEL = board
COCOTB_TEST_MODULES = bench_board
export PYTHONPATH := $(ROOT)/sw:$(ROOT)/sw/tests:$(CURDIR):$(CURDIR)/../pico:$(CURDIR)/../pc:$(CURDIR)/../../sim:$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim
