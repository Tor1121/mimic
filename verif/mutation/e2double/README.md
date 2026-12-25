# Seed 25 survivors

From the repository root run `python3 -B verif/mutation/e2double/check.py`
with Icarus, PDK_CELLS and PDK_SRAM as in mutate.py. It requires a passing
original and the specific false-frame failure on the mutant. Run
`python3 -B verif/mutation/e2double/prove.py` with Yosys for the six comparisons.
Both use mutate.py's 240-fault sample and temporary copies. Locations omit
`src/mimic_` and `.v`. Verdicts concern the chip after reset, one fault at a time.

| Fault | Verdict | Evidence |
|---|---|---|
| core:404:35 | No, Yosys | Flattened latch and SRAM builds produced byte-identical optimized netlists. Only setup changes, and the latch gates use go. |
| mrx:70:60 | Yes | Tracking loses a missing-edge timeout at phase 23. After 75 samples the original still waits for frame on virtual pin 27 (SPI EXECCTRL 8001f000), then passes a clean frame. The mutant falsely releases WAIT (0001f000). |
| spi:146:42 | No, argued, not proved | Reset raises bus_we for the first active edge with address and data zero. CTRL already has all machines disabled, neither restart field is set, and no store work is pending. |
| cfg:52:22 | No, Yosys | LATCH=1 already selects that branch for every writable bit. |
| fifo:57:42 | No, Yosys | The shorter all-zero replication still extends to zero when TX owns both banks. |
| fifo:99:31 | No, Yosys | With DEPTH_LOG2=2 the four RX count bits fill the entire level field. The changed padding is discarded. |
| seq:52:25 | No, argued, not proved | Reset address zero selects no sequenced latch. The extra go clears before SPI can request a write, with no page or stream pending. |
| seq:54:25 | No, argued, not proved | No setup or go qualifies the reset data. The first accepted request replaces the word before any consumer uses it. |
| sm:136:53 | No, Yosys | Only count five changes mux selection, and both inputs then equal five. |
| sm:499:25 | No, Yosys | The earlier destination two still wins. Destination three falls through with the same default controls as its empty arm. |
| sm:681:25 | No, argued, not proved | Reset clears held_valid, so replay cannot use held_dir. Any write that makes the held value valid also replaces its direction. |
| spi:144:23 | No, argued, not proved | Reset fills the CS synchronizer with ones, guaranteeing an unselected clock even with CS held low. This clears bitcnt before selection. |
| spi:146:79 | No, argued, not proved | Reset leaves bus_we low. The first data byte replaces all four bytes before or alongside the first write strobe. |

The five block comparisons use default parameters, behavioral storage and
Yosys equivalence after async2sync. The core comparison keeps the named
cells and macro opaque. The pin test uses their simulation models.
