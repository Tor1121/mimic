# Mimic: top-level convenience targets. `source <tools>/env.sh` first
# (see tools/setup_env.sh).
.PHONY: all sw oracle formal lockstep chip gl latches synth regs lint clean

all: regs lint sw lockstep chip

regs:            ## regenerate src/mimic_regs.vh from sw/mimic/regs.py
	cd sw && python3 -m mimic.regs > ../src/mimic_regs.vh

lint:            ## Verilator lint of the whole chip
	cd src && verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSEDPARAM -Wno-UNUSEDSIGNAL \
	    --top-module tt_um_tor1121_mimic tt_um_tor1121_mimic.v mimic_spi.v mimic_core.v mimic_sm.v mimic_fifo.v mimic_cfg.v mimic_seq.v mimic_crc.v mimic_mrx.v mimic_store.v

sw:              ## assembler (vs pioasm) and reference-model tests
	cd sw && python3 -m pytest -q tests

oracle:          ## reference model vs rp2040js on random programs (CASES=, SEED=); needs node
	cd verif/oracle && npm install --no-audit --no-fund --silent && \
	    python3 differential.py --cases $(or $(CASES),3000) --seed $(or $(SEED),1)

formal:          ## proofs by induction (SymbiYosys): FIFO pair, write sequencer, SPI block, stall watchdog, reset synchroniser, store, configuration latches, CRC unit, Manchester receiver, a machine's control
	python3 verif/formal/one_taker.py --faults
	python3 verif/formal/premises.py --faults
	python3 verif/formal/same_build.py --faults
	cd verif/formal && sby -f filter_switch.sby
	cd verif/formal && for u in mrx48 mrx_track; do sby -f $$u.sby prove cover || exit 1; done
	sh verif/formal/e1/run.sh
	cd verif/formal && sby -f fifo.sby
	cd verif/formal && sby -f seq.sby
	cd verif/formal && sby -f wdt.sby
	cd verif/formal && sby -f divider.sby
	cd verif/formal && sby -f fresh.sby
	cd verif/formal && sby -f reset.sby
	cd verif/formal && sby -f store.sby
	cd verif/formal && sby -f spi.sby prove cover fastwrite fastcover prove_off fastwrite_off fastcover_off
	cd verif/formal && python3 mutate_spi.py
	cd verif/formal && for u in cfg crc mrx sm; do sby -f $$u.sby prove cover || exit 1; done
	cd verif/formal && sby -f mrx.sby boundary && sby -f sm.sby boundary
	cd verif/formal && python3 mutate_units.py
	python3 verif/mutation/window/prove.py
	python3 verif/mutation/window/host.py

lockstep:        ## RTL vs model, every register, every clock (SEEDS=, CYCLES=)
	$(MAKE) -C verif/lockstep

chip:            ## whole-chip tests through the pins (SPI host)
	$(MAKE) -C test

synth:           ## Yosys area estimate against the IHP cell library
	flow/synth.sh mimic_core core

gl:              ## gate-level: Yosys netlist + IHP cell models, same pin-level tests
	flow/gl_netlist.sh
	flow/gl_sim.sh

latches:         ## structural check of every latch enable in the gate-level netlist (after `make gl`)
	python3 verif/netlist/check_latches.py flow/reports/chip_gl.v

clean:
	rm -rf test/sim_build verif/lockstep/sim_build test/results.xml verif/lockstep/results.xml
