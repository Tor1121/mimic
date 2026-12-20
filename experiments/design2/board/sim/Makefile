# Use the source list of the actual 48 MHz revision and the existing PLL model.
ROOT := $(abspath ../../../..)
FPGA := $(ROOT)/flow/fpga/de10_standard
REV := $(FPGA)/de10_mimic_48.qsf
SHARED := $(FPGA)/$(shell awk '$$1=="source" {print $$2}' $(REV))
VFILES := $(shell awk '$$3=="VERILOG_FILE" {print $$4}' $(SHARED))
DEFINE := $(shell awk '$$3=="VERILOG_MACRO" {gsub(/"/,"",$$4); print $$4}' $(REV))

SIM ?= verilator
TOPLEVEL_LANG := verilog
COCOTB_TOPLEVEL := tb
COCOTB_TEST_MODULES := bench_sim
SIM_BUILD ?= sim_build/$(SIM)
COCOTB_RESULTS_FILE ?= $(SIM_BUILD)/results.xml
VERILOG_SOURCES := $(addprefix $(FPGA)/,$(VFILES)) $(FPGA)/sim/altera_pll_sim.v
COMPILE_ARGS += -I$(ROOT)/src -D$(DEFINE)
CUSTOM_COMPILE_DEPS += $(REV) $(SHARED) $(ROOT)/src/mimic_regs.vh
export PYTHONPATH := $(FPGA)/sim:$(CURDIR)/../../ethernet48:$(ROOT)/sw:$(ROOT)/sw/board:$(ROOT)/sw/tests:$(PYTHONPATH)

ifeq ($(SIM),verilator)
COMPILE_ARGS += --timing
VERILOG_SOURCES += $(CURDIR)/pins.v
else
VERILOG_SOURCES += $(FPGA)/sim/tb.v
endif

.PHONY: check
check:
	cd $(ROOT) && PYTHONPATH=sw python3 -m mimic.asm -f py experiments/design2/paced48/pace.pio | cmp - experiments/design2/board/pace48.py
	$(MAKE) sim

include $(shell cocotb-config --makefiles)/Makefile.sim
