# Adopting E1 in January

**Draft rehearsal. Do not merge.** No adoption decision has been made.
The branch changes `src/`. Require a complete passing build of the exact
proposed revision and an explicit yes from the owner. Review again after
any source change. A successful simulation or an earlier routed chip
cannot satisfy this gate.

## What a user changes

Existing binaries, host sequences, SPI pin assignments, ID and page format
stay the same at reset. The ID cannot distinguish the images. Identify the
image by its build digest. Leave the four new words at zero to reproduce
legacy behavior. Older code must avoid writing formerly unused addresses.

| Word | How to opt in | Effect |
| --- | --- | --- |
| 0x67 PIN_MATCH_B | `host.pin_match({2: 1, 5: 0}, second=True)` | Independent of 0x60 on input 26. High half selects pads, low half gives levels. Input 30 reports a nonempty match one clock later. Writes to pin 30 still serve paging. |
| 0x69 MRX_CLOCK | `host.manchester_rx_clock(48, follow=True)` | 0 selects 40 MHz, 1 fixed 48 MHz, exactly 2 tracking 48 MHz. Other words use bit 0. Disable the receiver first or hardware ignores the write. The helper verifies readback. Set the board clock separately and budget transmit timing again. |
| 0x6A PIO_COMPAT | `host.pio_compat(outputs=False, measured=True)` | Selects only bit 6. Calling without arguments enables bit 0. Each call replaces the whole setting. |
| 0x6B PAGE_ORDER | `StoreHost.page_fair()` on the connected instance | Bit 0 rotates from the last serviced machine on handoff, wrapping to the lowest pending request. Idle starts lowest. Zero restores fixed priority. |

The second comparison uses the configuration write sequencer. Wait for
completion before relying on it. The other three controls are direct.
Use the same host instance for setup and clear. Its software remembers
options it wrote. Reset after another host or raw writes.

The merged [registered USB input](../verif/usb_registered/README.md)
is a separate driver option. It defaults off, uses the first comparator
and needs a third synchronized input tied low. Leave the original input
mapping in place when using it. Its split-edge results are simulations.

With rotation enabled, a fresh request on a quiet edge completes within
396 further clocks for machines 0–2 or 397 for machine 3 if the host stays
quiet. This counts through hold release. The first new instruction comes
later. One pending page per machine means a host can still replace a request.
Unrestricted host accesses can still starve the engine.

## PIO options

Configure the block after reset or stop and restart **all** machines
before changing modes. Never switch into measured mode in a live IRQ
wait. The saved flag index can be stale. Install EXECCTRL after enabling
outputs. Clearing bit 0 clears its extra fields.

| Bit | Meaning when set |
| --- | --- |
| 0 OUTPUTS | EXECCTRL bit 17 retains the last main write, bit 18 qualifies OUT, bits 23–19 select the enable bit in the shifted value before pin mapping. Use `cfg.set_out_special(True, True, 8)` to use data bit eight. A suppressed write releases the claim on that edge. A lower writer can win. Side-set remains independent. |
| 1 MOV | Reserved operation 3 inverts and reverses. |
| 2 IGNORE_DELAY | Ignore a host-forced instruction's own delay. Issue still takes the next clock. |
| 3 PAD_INPUTS | Read zero on virtual pins 16–31. Leave clear to read matches, IRQs, line and CRC status through pins. |
| 4 INPUT_STAGE | Add one clock to sampled pad input, including feedback and match sampling. Retest cycle budgets. |
| 5 | Reserved, always reads zero. |
| 6 MEASURED | Qualify MOV PINS by the post-operation data bit when inline enabled. Nonzero FIFO indices transfer ordinary words with TX_PEEK off. INSTR reads the program at PC. EXEC_STALLED includes a blocked child after issue. Forced children can run while disabled. A force can replace an EXEC but preserves a paused delay and IRQ wait. |
| 7 V0 | Suppress MOV PINDIRS and WAIT JMPPIN independently of bit 6. Leave clear when using those extensions. |

With bit 6, IRQ WAIT advances the PC and writes side-set once on issue.
A lower writer can take over while the flag is pending. The final poll
consumes a tick. Ordinary WAIT still repeats side-set. A new IRQ WAIT can
replace the saved flag. **Watchdog hazard** — if a timeout redirects a
measured IRQ WAIT with delay, the recovery PC can be correct while the
first recovery instruction waits up to 31 extra ticks. Avoid relying on
immediate recovery in this combination. The rehearsal preserves E1 exactly.

## Source and review

Start at `d369219` on main. Merge `d7801d5` first. In a separate clean
checkout of `25a1fff418cd6f2331195b4dfbae7309fe1f4255` run
`python3 experiments/design3/stage.py ../e1 --variant e1`.
Apply its indexed patch against its original base with three-way merging.
Main advanced to `fd01b0d` during verification. Merge that revision too.
It adds final-chip and phase checks without changing the source, host
or model. The experiment advanced to `e1ba0df` with the same staging
script and identities. The runs here use the original pinned checkout.
The staged tree is `7b1f0c7a9351f63507c05f35999b32d04a915a90`.
The staged src is `7239f6f45000627f9e97f9d0e987a4254d120329`.
The src tree after both dev4 fixes is `945759f056e7526925df7302ee953326daeafea7`.

Merge `96fb3bd` from main after the dev4 routing fix. This brings in the
registered input option, passive receivers and new evidence pages.
`git diff 7b1f0c7 HEAD -- sw/mimic` now lists only the three drivers
`passive.py`, `usb_device.py` and `usb_reports.py`. All three match that
main revision. The E1 host, register definitions and model are unchanged.

After the main merge, apply `git cherry-pick 92d4f51b` once. This is
`82035b8` on the rehearsal branch. Stage layouts from the updated branch
with [corner.tcl](../verif/layout/corner.tcl) alongside the repair
planner. The original experiment checkout remains the comparison copy.

`git diff 7b1f0c7 HEAD -- src` must show exactly two files. E1's RTL
and generated header are intact.

- **src/config.json** uses the original memory outline throughout.
  CheckPowerGrid replaces the older custom grid step. Native IR and
  extraction replace the two temporary-outline substitutions. The global
  illegal-overlap stop is off because the mandatory supply job checks
  each overlap against stripe and macro geometry. Rule boxes still get
  their own check.
- **src/librelane_plugin_mimic_repair.py** adds a hook only to the
  provisional timing step. It records the units and library reads and
  writes `resolved.sdc`. The planner still requires the units, one corner
  and three libraries before choosing any repairs.

Outside `src/`, [the guide planner](../verif/layout/obstacle.py)
now calls `block.getTech()` directly in `Project.RepairRouting`.
The file matches the dev4 adaptation at `782452a` byte for byte
(SHA-256 `bd8c1270abc131885a434e77f1e3709062c1809b6357392772737893671ad89d`).
No clock routing setting changed.

## Local evidence

See [the run record](#run-record) for commands and outcomes. The
[recording adapter](../verif/silicon/replay_e1.py) replays the saved
transactions with mask 0xDF and rebuilds the comparisons. Of 1,036
observations, 1,011 agree. This includes 300 inferred from an old aggregate.
Of 736 individual observations, 711 agree. The 25 differences are 23
unsupported width cases and two enabled restart observations. There is
no remaining idle-host discrepancy in supported programs in this sample.
This says nothing about exact restart latency or analog edges.

## Physical record

**E1 LAYOUT PENDING — no physical results for this source.**

**First layout run with the timing hook** — none yet on this branch.
The first revision with the fix is `82035b8`. Record the first run ID and
attempt here after verifying the provisional timing reports, even if a
later step fails.

After a complete successful build, download its original GDS_logs zip.
Run `python3 tools/e1_layout.py ARTIFACT_ID PATH_TO_ZIP` in a clean
checkout with the build commit fetched and authenticated read access
through gh. Start at the repository root with the build archives and job
logs still available. The script checks the digest, both Git source trees,
clock, flow and final metrics. It uses the [final-chip reader](final-chip.md)
to check the submitted files, reports, pin suite, netlist hash, attempt and
job results against that same build. Then it fills the single
record linked throughout the docs. Review the diff. It never dispatches a
build. Check the replacement independently against the archived reports.

Require the full flow, extraction, all three corners including electrical
limits, power continuity and voltage drop, every rule marker and overlap,
antenna, LVS, precheck, routed pin suite, latch checks, equivalence and
published artifacts. Inspect timing with delays, memory paths and both
sample edges. Repeat the timed receive sweep and power measurements.
Report the 1 ns reset test and one-period pad release separately. The
archived trial failed the former at all three corners. Require all 64
timed cases at each corner, continuing unfinished runs. Reconcile the build-of-record test and front pages against
that reviewed evidence before approval. Repeat the complete build on the
final candidate. Keep the historical build identifiable.

## Board session

Rebuild and label both 40 and 48 MHz images from the reviewed commit.
Record tool versions, timing, image and host hashes, clock, wiring, raw
serial output and captures. Repeat the [bench sheet](bench-session.md)
from cold reset with options off, including self-test, store, analyser,
peers, keyboard enumeration and cable pings with losses counted.
Repeat after reconfiguration. Verify default readback and clear.

Then exercise two addresses at once, empty masks and input latency.
Compare fixed and tracking windows on the same 48 MHz receive traffic
against 40 MHz, including drift, phase, bad frames and back-to-back
replies. Check live clock writes are rejected. Contend all four page
loads with and without polling. Record grants, holds, release and stream
integrity. Capture sticky handoff on both levels and enables. Repeat the
Pico probes with default and selected modes, including forced EXEC, FIFO
indices, restart parity, IRQ WAIT side-set, watchdog recovery and feedback.
Archive mismatches and repeat with a second capture. Board success cannot
establish manufactured pad performance.

## Rollback

Before adoption, leave main alone and close the draft. Use a clean
`git switch main` and fast-forward to the reviewed main revision. Restore
its matching host and known image together. Reset and reload programs,
store data and settings. After a merge, create a rollback branch from
current main and use `git revert --no-commit -m 1 MERGE_SHA` for the
single adoption merge, after verifying its first parent was main. Commit
with `[skip ci]`, inspect the result against that parent, preserve subsequent
unrelated changes and repeat build, approval and board gates. Clearing
options alone leaves different hardware installed.

## C2 fallback differences only

Stage `--variant c2` at the same revision. Its pre-dev4 src is
`5aa1621c16e379abdc66c1c9c7df9bf86a45f6b4`. Only mimic_core.v,
mimic_sm.v, mimic_regs.vh and the host, model and regs Python modules
differ between staged variants. The PIO mask falls to 0x1F. Bits 6 and 7
and their helper arguments disappear. MOV PINS loses qualification,
MOV PINDIRS and WAIT JMPPIN remain active, indexed FIFO and EXEC status
return to legacy rules, and forcing can discard a wait or delay.
IRQ WAIT repeats side-set. The measured watchdog interaction disappears.
The recorded comparison falls to 910/1,036 with 16 supported idle-host
differences. Replace E1-specific expectations, proof and mutation targets
and report source pin with C2's independently reviewed equivalents.
Rebuild and repeat the same gates for that source. No fallback code is
applied here.

## Run record

Run from the repository root with the simulator, board tools, cell
models, example directories and assembler on the environment paths.
Use a fresh output directory for each run. Here `../d3` is the clean
reference checkout above and `$D` is its absolute experiments/design3
directory. Set `$out` to an absolute path and `$p` to the SRAM model
directory (local kit revision `e73adb4045731ddec21634146d536380057f6a26`).
Use separate build and results paths for concurrent simulator jobs.
The two staged worktrees share the local Git objects.

### Reproduction

```sh
make lint
bash flow/gl_netlist.sh && make latches
python3 -m unittest discover -s verif/final
python3 verif/final/inventory.py --lines
python3 verif/final/inventory.py --write
python3 verif/final/inventory.py
bash verif/phase/build.sh "$PWD/src" "$out/phase"
PYTHONPATH="$PWD/sw:$PWD/verif/final" python3 verif/phase/control.py "$out/phase/chip.so"
(cd sw && python3 -m mimic.regs | cmp - ../src/mimic_regs.vh)
python3 -m unittest discover -s verif/layout
python3 check.py docs
make -C verif/replay check
# Use bash. In sw, first with the packaged decoders, then with the pinned
# CLI, decoder paths and library from tools/setup_device_decoders.sh.
cd sw
export PYTHONPATH=../verif/replay:. IR_IRMP_40MHZ=1
mapfile -t device < <(grep -lE 'MIMIC_DECODERS|^from test_device_protocols import .*\bpinned\b' tests/test_*.py)
REPLAY_LOG="$out/common.tsv" python3 -m pytest -v -ra -p recorder tests "${device[@]/#/--ignore=}"
# Switch decoder environments here. Include MIMIC_DECODERS.
REPLAY_LOG="$out/device.tsv" python3 -m pytest -v -ra -p recorder "${device[@]}"
REPLAY_LOG="$out/repeat.tsv" python3 -m pytest -q -ra -p recorder tests/test_board_limits.py -k 'display_nine or caliper'
python3 examples/dmx_demo.py "$out/dmx.vcd"
cd ..
# Each held-out file ran in a separate process, two at a time.
# The pinned decoder environment remains active.
(
  set -e
  folder="$out/held"
  mkdir "$folder"
  git write-tree > "$folder/tree"
  cd sw
  export PYTHONPATH="$PWD/../verif/replay:$PWD:$PWD/tests" folder
  run_one() {
    local stem="$folder/$(basename "$1" .py)"
    REPLAY_LOG="$stem.tsv" python3 -B -m pytest -q --color=no -rs -p recorder "$1" > "$stem.log" 2>&1
  }
  export -f run_one
  files=("$PWD"/../verif/heldout/runs{,2,3}/*/test_*.py)
  test "${#files[@]}" = 39
  printf '%s\0' "${files[@]}" | xargs -0 -n1 -P2 bash -c 'run_one "$1"' _
  cat "$folder"/test_*.log > "$folder/pytest.log"
  cat "$folder"/test_*.tsv > "$folder/heldout.tsv"
  python3 "$D/checks/receipt.py" heldout "$folder"
)
(cd sw && python3 -m pytest --collect-only -q tests)
(cd sw && PYTHONPATH=../verif/replay:. REPLAY_LOG="$out/docs.tsv" python3 -m pytest -q -ra -p recorder tests/test_docs.py tests/test_e1_layout.py tests/test_build_of_record.py)
make lockstep
make -C verif/lockstep STORAGE=latch
make -C verif/lockstep SEEDS=20 CYCLES=5000 STORAGE=ff
make -C verif/lockstep SEEDS=20 CYCLES=5000 STORAGE=latch
make -C verif/lockstep COCOTB_TEST_MODULES=pin_contract,test_collisions,wait_edges,long_run_finds,window_bus
python3 -B "$D/checks/pins.py" . "$out/latch-edges" edges --storage latch
(cd test && make FST=-none)
(cd test && PYTHONPATH=../sw/tests make FST=-none COCOTB_TEST_MODULES=window_pins,wait_bursts,test_ethernet_store_chip)
(cd test && make FST=-none SIM_BUILD="$out/macro" COCOTB_TEST_MODULES=test_store_chip \
  MACRO_ARGS="-DMIMIC_SRAM_MACRO $p/RM_IHPSG13_1P_core_behavioral_bm_bist.v $p/RM_IHPSG13_1P_1024x16_c2_bm_bist.v")
FST=-none python3 -B "$D/checks/pins.py" . "$out/links" features overlap reports retry timer recover return image
python3 verif/mutation/unnoticed/host.py
python3 verif/mutation/window/host.py
python3 verif/mutation/unnoticed/more.py
PYTHONPATH=sw python3 verif/store_edges.py model
python3 verif/store_edges.py rtl
make -C flow/fpga/de10_standard/sim
make formal
(cd verif/formal && sby -f pin_plan.sby)
python3 verif/formal/programs/run.py
sh verif/formal/program/run.sh
python3 -B verif/formal/e1/legacy.py ../d3 "$out/legacy"
python3 -B "$D/measured/equivalent.py" a "$out/a" --separate
python3 -B "$D/measured/equivalent.py" c2 "$out/c2" --separate
python3 -B verif/silicon/replay_e1.py ../d3 "$out/recordings"
python3 verif/mutation/e1.py
python3 -B verif/mutation/main_e1.py ../d3 "$out/mainfaults"
python3 -B verif/mutation/settle/verify.py
# Materialize the C2 source object for the change inventory only.
python3 "$D/stage.py" ../c2 --variant c2
python3 -B "$D/faults/e1/worker.py" "$out/faults"
```

The original formal target and the additions now in it ran as separate
jobs. The additions are `sby -f mrx48.sby` and `sby -f mrx_track.sby`
in verif/formal and `sh verif/formal/e1/run.sh` at root.
Each proof or cover needs its own successful exit, including intentional
counterexamples where required.

### Results and failures

After merging main in `06a776a`, we reran the documentation, layout utilities,
final-chip fixtures and complete software suite with replay. The other
hardware, recording and held-out results below are from the earlier
rehearsal on the same RTL.

- Lint and generated-header comparison passed. All 45 layout utility
  tests passed after the timing fix, including the new [corner record
  test](../verif/layout/test_corner.py). The previous 44 passed before
  and after merging `96fb3bd`. The [guide lookup
  regression](../verif/layout/test_detour.py) failed with an
  `AttributeError` at the old `getDb()` call. It now checks all three
  layer lookups on a block with the dev4 interface. No chip layout was used.
  All 388 checks in `python3 check.py docs` passed.
- With the timing hook, all 45 layout tests also passed in a clean
  `git archive HEAD` copy. An initial partial archive lacked `info.yaml`
  for the clock test. The full copy includes it. The layout reader,
  legacy proof and mutation verifier now require the updated src tree.
  All three rejected the earlier tree in local checks. Both legacy
  proof fills and all 83 mutation follow-ups passed again.
- Each storage implementation passed 22/22 tests at both lockstep
  settings. The 20-seed random test compared 89,379 cycles at 4,000
  clocks per seed and 109,379 at 5,000, including setup. Each storage
  implementation also passed 36/36 bus and edge tests.
- The package passed 64/64 RTL cases with no skips. Checked the XML
  against all 64 names in the timed manifest. The seven extra package
  cases and 15 store cases using the process memory model passed. The
  reference driver passed six feature tests, two concurrent workloads,
  two report tests, one retry, one timer, one recovery, two return paths
  and one image test. Some of these repeat package cases. The board
  wrapper simulation passed six tests at 24 MHz and three at 48 MHz.
  Checked XML with `python3 -m cocotb_tools.check_results FILE`.
- Formal jobs reported 54 passes including covers and the pin plan.
  All three required counterexamples occurred, including the nested
  job with exit 2 that the parent checks. The 11 program timing checks
  passed and all 11 negative controls failed as required. The original
  formal target caught 70 SPI faults, 12 unit faults and seven host
  faults, each with the required mismatch.
- Local synthesis passed the structural check for 2,963 latches and
  168 enables. This netlist has no routing delays. The 15 final-chip
  evidence tests and the build reference index passed. The phase
  control passed 128 low-speed and 16 full-speed reads. Its compile
  warned about the unused hostfilt output on the core replay wrapper.
- Across all 3,222 unique software IDs, 3,189 passed, 32 had their
  expected failures and one failed the historical build pin. Zero skipped.
  All 8,142 replayed models matched over 115,731,728 clocks. The recorder
  excluded 43 intentionally altered models.
- The common suite ran in five groups of files, including one group
  for documentation and reports. Together they had 3,066 passes,
  32 expected failures and the build failure, with 8,019 models and
  111,871,697 clocks. The decoder group below completes the suite.
  We compared the combined logs with a fresh collection and counted
  each ID once, using the archive rerun described below. The 51 new
  IDs cover 30 document checks, three picture checks, 15 registered
  input cases, two keyboard comparisons and one assembler example.
- Pinned decoder suite passed 123 tests, 123 models, 3,860,031 clocks.
  Four extra display and caliper checks passed over 108,557 clocks.
  An earlier focused rerun with the first eight report cases passed 62 tests,
  87 models and 794,594 clocks. These counts overlap the full suite.
- Separately, 39 held-out files produced 727 passes and the six
  expected caliper and seven-toggle failures. This is the pinned
  experiment's rounds 1–3 suite. The separate archived rounds 4 and
  4B rely on additional external judges and are outside that run.
  The experiment reader
  verified the IDs and counts. All 916 models matched over 128,455,369
  clocks with zero exclusions.
- The Pico replay passed 318 plus one tests, 353 models and 163,603
  clocks. Every regenerated E1 prediction equals its archived entry.
  See the board differences above.
- Output selector, history and mapping induction passed and caught
  all three controls. Page structure, idle and safe polling passed with
  12, 16 and 19 witnesses. Fixed priority and occupied host gave both
  required counterexamples. Measured properties passed for all four
  machines with eight witnesses each and caught all ten seeded faults.
- The direct old-address proof compared 5,380 shared state bits, all
  outputs, instruction selections and 94 memory interface bits against
  main. Both fills passed, including a positive activation witness and
  a nonempty legal-input check. It holds 72 controls at reset and leaves
  175 added bits free. This is the flip-flop implementation.
- Against C2, 5,608 shared bits agreed with the added controls off.
  Against the two-feature parent, 5,418 agreed with PIO options and
  rotation off. Both initialization fills and activation witnesses passed.
- Against main, the clean trace passed 16,641 clocks. Planted every
  edit the generator offers that touches a new or replaced line of
  Verilog, including the header. See [all 417 edits](../verif/mutation/e1-results.tsv).
  There were 325 known-value mismatches, nine build rejections (six
  nonconstant resets, one undriven bank and two loop limits), and 83
  with no external difference on this trace. The follow-up settles all 83.
  The external check observes the bus, levels, enables, interrupt and
  FIFO indications. It cannot see every internal change. In developing
  the stimulus, a different variant's immediate-force example failed.
  The E1 check issues on the next clock and verifies that a lower
  four-bit write preserves the upper nibble.

| File | Planted | First trace detections | New pin detections | Proved equivalent | Build rejected | Open |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| mimic_core.v | 91 | 66 | 17 | 3 | 5 | 0 |
| mimic_mrx.v | 103 | 67 | 31 | 5 | 0 | 0 |
| mimic_regs.vh | 6 | 5 | 0 | 1 | 0 | 0 |
| mimic_sm.v | 188 | 162 | 20 | 4 | 2 | 0 |
| mimic_store.v | 29 | 25 | 2 | 0 | 2 | 0 |
| **Total** | **417** | **325** | **70** | **13** | **9** | **0** |

**395 detected, 13 proved equivalent after reset, nine build rejections.
No edits remain open.** The [per-edit results](../verif/mutation/settle/results.tsv)
use the same IDs as the original trace. See the
[tests and proofs](../verif/mutation/settle/README.md) for reproduction.

- All 70 pin tests passed on clean E1 and failed with the corresponding
  single edit. There were 41 SPI MISO mismatches and 29 GPIO12 mismatches.
  The tests used flip-flops in 58 cases and process latch models in 12.
- Induction proved receiver edits 92, 134, 143, 157 and 194 equivalent.
  For both storage implementations, the reset and induction checks
  proved edits 6, 72, 76 and 320–323 equivalent. Header edit 200 gave
  identical logic in both. Both negative controls found counterexamples
  as required. These proofs cover digital operation from reset with
  one edit at a time.
- The independent E1 fault campaign uses the byte-identical staged RTL,
  changing one expression per build relative to C2. Clean replay passed
  11,671 clocks. Of 120 edits, 117 caused known-value mismatches on that
  trace. Edits 2 and 79 failed compilation checks on nonconstant resets.
  Edit 80 changed wait_index reset from 0 to 1. Internal lockstep caught
  it at reset. The new pin test for the same edit (348 here) deliberately
  switches into measured mode during a live legacy IRQ WAIT 1, exercising
  the [documented stale-index hazard](#pio-options). SPI reads PC 1 on
  clean E1 and 0 with the edit. That brings this separate campaign to
  118 detected and two build rejections. The directed campaign detected
  six of six including that repeat, spanning core, machine, receiver,
  store and header. Do not add the counts across campaigns.
- Setup failures included an incompatible simulator runtime and no USB
  directory for offline decoding. Used the native simulator executable
  with system libraries and an empty USB directory for the decoder.
  Interrupted the first misconfigured run at 106 passes and two decoder
  failures and restarted the full split suite. Built the pinned decoder
  library and CLI from source locally. No expectations were relaxed.
- On the post-merge run the sandbox blocked the empty USB directory
  mapping. After verifying two failing decoder cases outside it, we
  restarted the full software suite. The archive check found cached
  Python bytecode from earlier work. Moved the untracked caches out
  of the archive and reran
  `python3 -B -m pytest -v -ra -p recorder tests/test_heldout_3_results.py`
  from `sw` with the replay path above. All eight passed with zero
  replay clocks. No tracked archive file or test changed.

### Existing checks affected

- The dev4 merge changes test_sram_checks.py and test_build_of_record.py
  to require native outline handling and the replacement overlap gate.
  It extends test_macro_supply.py to exercise invalid overlaps.
- The front-page assertion in test_build_of_record.py requires the
  archived build label and E1 warning. **Its original source-tree
  comparison still fails** until the reviewed build replaces the record.
  Moved that assertion last so the archived figures are still checked.
  The documentation, report and build-record run had 362 passes and
  that source failure.
- The timed pin list in verif/final/order.txt now requires the 58
  previous cases plus six E1 cases. The standard package and lockstep
  module lists add cases without removing any. The two store edge
  runs passed. Clean SPI controls passed and the three host benches
  detected 2/2, 7/7 and 6/6 faults. The middle suite also runs in formal.
- The old fixed-priority store proof failed on rotating grants. The store
  harness now proves the original 200/300 bounds for fixed mode and
  checks rotating rank separately, with witnesses in both modes. The
  additional four-machine proof gives tighter rotation bounds.
- The isolation harness, boundary and debug assertions include all new
  settings, input 30, the virtual-input switch, field clearing, and
  EXEC_STALLED for blocked children. The four machine comparisons,
  merge, debug, boundary and negative controls passed.
- The tick fault generator now locates the WAIT comparison inside its
  V0 gate and the IRQ phase assignment on the stalled path. The original
  search found zero and two sites respectively. Both edits remain active.
  The imported output proof also accounts for MOV gating, V0 direction
  suppression and preserved delay on measured forces.
- The first starvation replay found the 198-clock recurrence but failed
  the known-value check. The simulator also dumps five function-local
  temporaries used only by the tracking receiver. The fixture exercises
  tracking before a second reset, checks reset modes, then repeats the
  original 640-clock experiment. All state bits remain checked. The
  recurrence at 0 and 198 now passes.
- The receiver proofs and covers for both added modes, four pin-plan
  jobs, all seven instruction cover jobs, all four decode and tick
  comparisons, and 32/32 tick fault witnesses passed. The scheduler
  proof covered four machines and detected 13/13 errors, including a
  change to the retained watchdog delay. That detection checks what E1
  does, without endorsing the behavior.
- Replay self-check passed. Of 35 passing SPI target tests, 34 failed
  after doubling the watchdog increment. The waveform demo received all six bytes.
- In verif/oracle, `npm ci --offline --no-audit --no-fund` followed by
  `python3 differential.py --cases 10000 --seed 1`, then the same driver
  with `--examples "$PIO_EXAMPLES" --cases 3400` and
  `--examples "$PIO_THIRD_PARTY" --cases 3000`, found zero differing
  cases over 1,194,029, 609,513 and 500,226 compared instructions.
  The oracle's normal early stops still apply. In sw,
  `PIO_EXAMPLES="$PIO_THIRD_PARTY" python3 -m pytest -q tests/test_asm_vs_pioasm.py`
  passed all 71 cases after the merge.
