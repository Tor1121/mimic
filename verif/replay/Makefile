# The chip's Verilog given, clock by clock, what a test gives the reference
# model: see README.md.
#   make                the compiled simulation (needs Verilator and a C++ compiler)
#   make heldout        every test of the 16 held-out runs, replayed (needs the round's sigrok decoders,
#                       as each run's test file says: SIGROKDECODE_DIR, LD_LIBRARY_PATH)
#   make heldout3       the same for the 23 runs of the third round
#   make check          the replay notices a fault planted in a copy of the Verilog
ROOT := $(abspath $(CURDIR)/../..)
SRC  ?= $(ROOT)/src
CORE := mimic_core.v mimic_sm.v mimic_fifo.v mimic_cfg.v mimic_seq.v mimic_crc.v mimic_mrx.v mimic_store.v
OBJ  ?= obj_dir
VFLAGS := --cc --exe --build -j 2 -O3 --x-assign 0 -Wno-fatal -Wno-DECLFILENAME -Wno-UNUSEDPARAM -Wno-UNUSEDSIGNAL
RUNS := $(sort $(wildcard $(ROOT)/verif/heldout/runs/*/test_*.py $(ROOT)/verif/heldout/runs2/*/test_*.py))
RUNS3 := $(sort $(wildcard $(ROOT)/verif/heldout/runs3/*/test_*.py))

.PHONY: all heldout heldout3 check clean
all: $(OBJ)/Vreplay_top

$(OBJ)/Vreplay_top: replay_top.v replay.cpp $(addprefix $(SRC)/,$(CORE)) $(SRC)/mimic_regs.vh
	verilator $(VFLAGS) --Mdir $(OBJ) -I$(SRC) --top-module replay_top replay_top.v $(addprefix $(SRC)/,$(CORE)) $(CURDIR)/replay.cpp -CFLAGS -O2

heldout: all
	rm -f heldout.tsv
	cd $(ROOT)/sw && for t in $(RUNS); do \
	    PYTHONPATH=$(CURDIR):. REPLAY_LOG=$(CURDIR)/heldout.tsv python3 -m pytest -q -p recorder $$t || exit 1; done
	python3 summary.py heldout.tsv

# the 23 runs of the third round (their tests import sw/tests/sigrok.py: hence "tests" on the path)
heldout3: all
	rm -f heldout3.tsv
	cd $(ROOT)/sw && for t in $(RUNS3); do \
	    PYTHONPATH=$(CURDIR):.:tests REPLAY_LOG=$(CURDIR)/heldout3.tsv python3 -m pytest -q -p recorder $$t || exit 1; done
	python3 summary.py heldout3.tsv

# the watchdog made to count by two in a copy: the SPI target's tests must then differ
check: all
	rm -rf mutant && mkdir mutant && cp $(SRC)/*.v $(SRC)/*.vh mutant/
	sed -i "s/wdt_cnt <= wdt_cnt + 24'd1/wdt_cnt <= wdt_cnt + 24'd2/" mutant/mimic_sm.v
	! cmp -s mutant/mimic_sm.v $(SRC)/mimic_sm.v
	$(MAKE) SRC=$(CURDIR)/mutant OBJ=mutant/obj_dir all
	cd $(ROOT)/sw && PYTHONPATH=$(CURDIR):. python3 -m pytest -q -p recorder tests/test_spi_target.py
	cd $(ROOT)/sw && ! PYTHONPATH=$(CURDIR):. REPLAY_SIM=$(CURDIR)/mutant/obj_dir/Vreplay_top python3 -m pytest -q -p recorder tests/test_spi_target.py

clean:
	rm -rf obj_dir mutant heldout.tsv heldout3.tsv
