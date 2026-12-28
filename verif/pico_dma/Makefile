SRC := $(abspath ../../src)
RTL := $(wildcard $(SRC)/mimic_*.v)
obj_dir/Vport: port.v port.cpp $(RTL) $(SRC)/mimic_regs.vh
	verilator --cc --exe --build -j 4 -Wno-fatal -I$(SRC) --top-module port port.v $(RTL) $(CURDIR)/port.cpp
