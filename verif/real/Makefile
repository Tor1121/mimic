SRC := $(abspath ../../src)
CORE := mimic_core.v mimic_sm.v mimic_fifo.v mimic_cfg.v mimic_seq.v mimic_crc.v mimic_mrx.v mimic_store.v

obj_dir/Vreplay_top: runner.cpp ../replay/replay_top.v $(addprefix $(SRC)/,$(CORE)) $(SRC)/mimic_regs.vh
	verilator --cc --exe --build -j 3 -O3 --x-assign 0 -Wno-fatal -I$(SRC) --top-module replay_top ../replay/replay_top.v $(addprefix $(SRC)/,$(CORE)) $(CURDIR)/runner.cpp -CFLAGS -O3
