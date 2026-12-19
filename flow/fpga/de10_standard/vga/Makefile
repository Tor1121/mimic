ROOT := ../../../..
SRC := $(ROOT)/src
RTL := $(SRC)/tt_um_tor1121_mimic.v $(wildcard $(SRC)/mimic_*.v)
export PYTHONPATH := $(ROOT)/verif/replay:$(ROOT)/sw:$(PYTHONPATH)

.PHONY: all replay board trace images
all: replay board

replay:
	$(MAKE) -C $(ROOT)/verif/replay
	python3 -m pytest -q -p recorder test_vga.py

board: trace
	python3 render.py sim_build/pins.bin --output sim_build
	cmp bars.png sim_build/bars.png
	cmp text.png sim_build/text.png
	python3 -m pytest -q test_render.py

images: trace
	python3 render.py sim_build/pins.bin

trace: sim_build/Vboard
	python3 check_board.py

sim_build/Vboard: board.sv ../de10_mimic.v ../sim/altera_pll_sim.v $(RTL) $(SRC)/mimic_regs.vh
	verilator --binary --timing -j 2 --Mdir sim_build --top-module board \
		-DMIMIC_48MHZ -DMIMIC_VGA -I$(SRC) -Wno-TIMESCALEMOD $(filter %.v %.sv,$^)
