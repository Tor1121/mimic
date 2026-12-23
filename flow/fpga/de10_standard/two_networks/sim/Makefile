# The board's file with E1's Verilog in it, tried through the header's pins.
#   python3 experiments/design3/stage.py /tmp/e1 --variant e1     (from the repository's root)
#   MIMIC_CHIP=/tmp/e1 make
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT = $(CURDIR)/../../../../..
ifndef MIMIC_CHIP
$(error set MIMIC_CHIP to a staged E1 tree)
endif
VERILOG_SOURCES = $(wildcard $(CURDIR)/../rtl/*.v) $(CURDIR)/../two_networks.v $(CURDIR)/../../sim/altera_pll_sim.v $(CURDIR)/board.v
COMPILE_ARGS += -I$(CURDIR)/../rtl
TOPLEVEL = board
COCOTB_TEST_MODULES = bench_board
export PYTHONPATH := $(MIMIC_CHIP)/sw:$(MIMIC_CHIP)/sw/tests:$(CURDIR):$(CURDIR)/../pico:$(CURDIR)/../../sim:$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim
