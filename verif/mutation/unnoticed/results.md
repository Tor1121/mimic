# Hardware faults that the checks missed

**Of 1,900 planted hardware faults, 14 do not build, standing checks
now catch 1,814 and 72 cannot change behaviour.** Machine-checked
proofs support 72 verdicts and 0 rely on reading the code.

The old checks finished without noticing **85 hardware survivors**.
Of these, 72 are equivalent, 10 change documented behaviour and three
show up only with SPI signals outside the specification. Pin tests now
catch all 13 observable changes.

Time limits hid **9 of the 10** changes to documented behaviour.
The old tool counted a timeout as a catch. Two of these edits timed out
in I and seven in M. The exception was `mimic_sm.v:648:55` in M.
It selected page 1 instead of page 9 and all the old checks passed.

This review uses the four-machine chip with four words per FIFO.
The source trees at `ac074b8` and `d93a33d` are identical. Each row
below represents one edit. **a** means no change visible to a program
or host. **b** means a pin test distinguishes the edit. `b*` means
the witness needs SPI startup or timing outside the specification.
All 72 equivalence verdicts use machine-checked properties on this
design. No verdict depends on a proof run only on the older design.

## Campaigns

Count each hardware edit in `python3 verif/mutation/mutate.py list`
once. Match the file, line, column and change in the job logs, keeping
the last result in the order below. For instance, an edit that first
timed out and later failed a pin test counts once as caught. [The ledger
test](../../../sw/tests/test_fault_figures.py) checks the arithmetic. The columns show the outcome before
the new pin tests. A survivor finished all checks. A timeout did not.

| Run key | Actions run | Hardware faults | Do not build | Caught | Survivors | Timed out |
|---|---|---:|---:|---:|---:|---:|
| I | 49861877561 | 1,035 | 3 | 1,030 | 2 | 0 |
| R | 49951843994 | 42 | 5 | 4 | 33 | 0 |
| M | 49946668435 | 400 | 2 | 388 | 10 | 0 |
| D | 49946690506 | 385 | 0 | 375 | 10 | 0 |
| Retry | 50014166926 | 38 | 4 | 3 | 30 | 1 |
| Total | | 1,900 | 14 | 1,800 | 85 | 1 |

I was interrupted. R retried edits including 19 survivors with matches
in the window table and 14 without. M covered the machines, SPI and the
top level. D covered the store, including six additional faults. Retry
covered the remaining 36 timeout locations.

**Build failures take priority.** Thirteen edits made loops run
forever. On a local repeat, Slang rejected all thirteen. For four
generate loops it reported a step limit, which the tool labelled as
an error because it expected the words “unroll limit”.

The remaining edit, `mimic_spi.v:141:13`, reversed the reset condition.
Yosys could no longer build the circuit for the SPI proof because the
reset value of `bus_we` depended on data. The new pin test also caught
this edit in simulation. It stays in the build failures so it counts
only once.

The current count is **1,800 + 13 + 1 = 1,814**. The last catch is
the inverted output below. A pin test saw the wrong value even though
the earlier check ran out of time. No timeout counts as evidence.

The older tool also changed four lines inside `FORMAL_GATES` in
`mimic_sm.v` (699:13, 700:13, 705:17 and 714:30). These edit a reference
or an assertion excluded from hardware. They do not count here.

## Longer rerun

The mutation workflow used `d93a33d`, `--timeout 7200` per check,
`--chip --shell`, all 12 shards, the latch library and the SRAM model.
The places expand to 38 edits. Only the true arms at SM 814:13 and
store 217:14 had timed out, but selecting by location retries both arms.
The **Retry** rows below give each survivor's exact edit and judgment.
The other results are listed here.

The unmodified chip passed. All 38 edits ran, with 30 survivors,
three catches, four invalid edits, one timeout and no harness errors.
Of the 30 survivors, 23 are equivalent and seven are observable. The
updated tool caught all seven. It also resolved the one remaining timeout
with an independent pin mismatch. The timeout alone gives no verdict.

| Place | Edit | Baseline result | Evidence |
|---|---|---|---|
| mimic_sm.v:192:47 | 6'd1 → 6'd0 | Invalid | Slang unroll limit. The ones loop no longer advances. |
| mimic_sm.v:595:35 | 6'd2 → 6'd3 | Caught by chip remaining | The new Manchester test also sees DBG_PADOUT 6000 → 2000 when the second half clears pin 14 beside the pair at 12. |
| mimic_sm.v:814:13 | active forced false | Caught by lockstep | Window initial shifts 00ffffff → 00000000. |
| mimic_store.v:214:41 | + → - | Invalid | Slang unroll limit in the array initialization loop. |
| mimic_store.v:217:14 | m_ren forced false | Caught by lockstep | No array read reaches the page loader. The retention test also fails at setup. |
| mimic_store.v:248:37 | + → - | Invalid | Slang unroll limit in the page pin loop. |
| mimic_store.v:269:41 | + → - | Invalid | Slang unroll limit in the pending page loop. |
| tt_um_tor1121_mimic.v:94:5 | Invert uo_out | Timeout in chip quick at 7200 s | **b** on rerun with the pin stage. MISO inverts too. Page setup 0000e028 → ffff1fd7. |

## What now catches the observable edits

The `lockstep` job in `.github/workflows/verify.yaml` runs both existing
host drivers and `more.py` after installing Icarus. Each checks a clean pass
and requires a specific failure on each separately planted copy. The
mutation tool runs the same SystemVerilog benches against its own temporary
source tree for `--chip` and shell edits. Calling the Python drivers from
the tool would instead test the repository sources and plant extra edits.
Only a fatal check from the bench counts as a detection. A missing
pass marker or compiler failure in this stage is a harness error.
A deadline still counts as a timeout.

```sh
python verif/mutation/window/host.py
python verif/mutation/unnoticed/host.py
python verif/mutation/unnoticed/more.py
python verif/mutation/mutate.py run --chip --shell --timeout 7200 \
  --places 'mimic_sm.v:648:55;mimic_sm.v:484:65;mimic_sm.v:651:40' --out /tmp/pins.json
```

Icarus 13 passed all three benches clean. A `--chip` run with the new
stage caught all 13 observable survivors plus the Manchester width edit.
A separate run caught both forced-false guards and the output inversion.
Neither run had a timeout or harness error.

`window/host.py` checks stuffing and the one-bit side page.
`unnoticed/host.py` checks retention with
a narrower SET after selecting page 8. `more.py` checks the neighbor of
a Manchester pair and five page mask boundaries. In the page cases SM0
stays disabled, the host forces an instruction with the relevant base
at pin 27, waits for the swap and reads SM_INSTR over SPI. Distinct
first instructions identify the page without probing internal state.

## Evidence on this design

Run with Yosys, SymbiYosys, ABC and Bitwuzla on PATH. Set `PDK_SRAM`
to the directory containing the two functional SRAM Verilog files
pinned by `.github/workflows/mutation.yaml`.

```sh
python verif/mutation/window/prove.py
python verif/mutation/unnoticed/prove.py
python verif/mutation/unnoticed/review.py
python verif/mutation/unnoticed/step.py
```

All 19 [window proofs](../window/README.md#proof-scope) passed here.
The planted negative control at store 263:17 failed the output
comparison. The nine [earlier proofs](README.md#reproduce) and ten
additional proofs in [the review script](review.py) also passed.

[`step.py`](step.py) checks the 30 edits previously judged by inspection.
For each site it uses the mutation tool to plant just that edit in a
temporary copy. It then repeats the comparison with a separate change
to the clean source. The `CASES` table gives each control's line and
substitution. All 30 comparisons passed and all 30 controls produced
counterexamples. A tool error or missing solver verdict fails the run.

The Window column gives the corresponding line and column at `15d4520`
in the same file. A dash means no old row.
For example, old SM 136:53 is today's side-set clamp at 137:53,
distinct from the current SET clamp at 136:53.

* **E** compares one transition with Yosys SAT. Both copies start with
  arbitrary identical register values and inputs. The comparison covers
  outputs, register data, clocks, resets and reset values. Equality for
  every such step preserves equality for any number of steps. Core and
  SM checks elaborate the four-machine core, keeping all four SMs for
  the SM edits. Unchanged child blocks at the comparison boundary supply
  arbitrary shared outputs and receive identical inputs. Store checks
  share the memory reply and compare address, data and both enables.
* **W** uses induction for the page word. It keeps the sequencer clocked
  from its all-zero reset state in the core with flop storage (see **C**).
  SM and receiver replies, SRAM data and other current register values
  are arbitrary and shared. The comparison checks their requests and
  next register values as in **E**. It allows only bit 16 of the held
  sequencer data to differ and only at IMEM_DATA. This exception applies
  to the state comparison alone. Every consumer sees the original full
  bus and sequencer data of its own copy. The control inverts the page
  word's low 16 bits.
* **C** compares sequencer effects, the two storage modes and repeated
  global loads. Requests can be arbitrary after two idle clocks.
  IMEM qualification follows the address. Setup opens the write sequence
  and the same decode and data hold through go. C checks the latch
  and flop at clock boundaries for both reset values.
* **P** compares SPI effects and proves the original issues no strobe
  in the first three clocks. The first-clock CTRL exceptions use **T**
  and the CTRL decode. The two startup witnesses and the short high
  have the quiet-start or read-load restrictions in the linked proofs.
* **S** checks pin masks, OSR feedback and refill implications.
  **T** checks stream distance, read tags, answer freshness and idle
  startup for either sequencer state. T allows a first CTRL access,
  then no second strobe.
* **L** compares all store outputs, including memory requests, for
  arbitrary shared memory responses. **B** checks the functional SRAM
  muxes with each changed connection. BIST_EN remains zero. The
  array implementation omits those ports.

These are single-edit RTL results. They do not cover other chip sizes,
combined faults, physical latch timing, gate simulation or silicon.

## All hardware survivors

| Current place | Edit | Run | Window | Verdict | Proof or clean → planted observation |
|---|---|---|---|---|---|
| mimic_cfg.v:52:22 | `if (LATCH) → if (1'b0)` | R | 52:22 | a | **C**. The flop samples at the end of setup when go opens the latch on the same held data. Masked bits stay constant. |
| mimic_cfg.v:52:22 | `if (LATCH) → if (1'b1)` | I | 52:22 | a | **C**. The latch sees that word through closing. Both reset polarities agree, including the XOR pair for reset-one bits. |
| mimic_core.v:351:53 | `- → +` | R | 346:53 | a | **E**. The two added leading zeros shift left and never enter the low four bits of sm_onehot. |
| mimic_core.v:358:31 | `4'd0 → 4'd1` | R | — | a | **E**. With four machines, the lowest padding bit is bit 4. INTR takes only wdt_w[3:0], so neither the read nor the IRQ changes. |
| mimic_core.v:359:31 | `4'd0 → 4'd1` | R | 354:31 | a | **E**. Only bit 4 of txnf_w changes. INTR takes bits 3..0, and FIFO status uses INTR. |
| mimic_core.v:360:31 | `4'd0 → 4'd1` | R | — | a | **E**. Only bit 4 of rxne_w changes. INTR takes bits 3..0, and FIFO status uses INTR. |
| mimic_core.v:401:35 | `& → \|` | R | 395:35 | a | **C**. Global addresses exclude SM writes. Extra setup repeats the held global load with the same data. Reset CTRL has no decode and latch go is unchanged. |
| mimic_core.v:501:17 | `32'd0 → 32'd1` | R | 495:17 | a | **E**. Iteration zero replaces bit 0 with SM0 RXFULL before any read. |
| mimic_core.v:502:18 | `32'd0 → 32'd1` | R | — | a | **E**. Iteration zero unconditionally writes all of FLEVEL[3:0] from the SM0 TX count. |
| mimic_core.v:518:21 | `32'd0 → 32'd1` | R | — | a | **E**. Only bit 0 changes. SM reads and whole-word arms including default replace it. The partial arms write bit 0 via CTRL enables, FDEBUG RXSTALL or IMEM_PTR address. |
| mimic_crc.v:170:44 | `- → +` | R | 161:44 | a | **E**. Two extra high zeros on the send seed cannot shift down into the four retained bits. |
| mimic_fifo.v:56:42 | `+ → -` | R | — | a | **E**. AW is 3. Joined RX still selects unsigned zero for TX depth, since two zero bits extend to four. The other arm is intact. |
| mimic_fifo.v:57:42 | `+ → -` | R | 57:42 | a | **E**. Joined TX still selects unsigned zero for RX depth after the narrower replication zero-extends. |
| mimic_fifo.v:98:31 | `4'd0 → 4'd1` | R | 98:31 | a | **E**. AW is 3, so the four-bit TX count fills the entire reported slice. Padding starts at bit 4. |
| mimic_fifo.v:99:31 | `4'd0 → 4'd1` | R | — | a | **E**. AW is 3. Only rx_cnt_w[4] changes, outside rx_level's [3:0] slice. |
| mimic_mrx.v:54:21 | `1'b0 → 1'b1` | R | 54:21 | a | **E**. IDLE never uses mid. Otherwise edge, seen and phase replace it before both uses. No mid bit is returned. |
| mimic_seq.v:52:25 | `1'b0 → 1'b1` | R | — | a | **C/P/T**. The extra go addresses CTRL with zero data. No latch decodes CTRL. SPI and the idle store cannot request a sequenced write or queue a retry during this first busy clock. |
| mimic_seq.v:53:25 | `7'd0 → 7'd1` | R | 53:25 | a | **C**. No enable until acceptance replaces the address. FSTAT has no sequenced write. |
| mimic_seq.v:54:25 | `32'd0 → 32'd1` | R | 54:25 | a | **C**. Acceptance replaces data before setup, including before a FIFO join comparison or pages update. |
| mimic_seq.v:55:25 | `5'd0 → 5'd1` | R | 55:25 | a | **C**. Reset mask is empty. Each IMEM acceptance replaces both pointer and mask before any word is enabled. |
| mimic_seq.v:56:31 | `1'b0 → 1'b1` | R | — | a | **C**. All four mask bits reset high, but setup and go reset low. Only IMEM_DATA uses the mask and its acceptance captures a fresh mask first. |
| mimic_seq.v:63:17 | `if (req_imem) → if (1'b1)` | R | — | a | **C**. Extra pointer and mask captures on other writes are hidden by sw_imem in both enables. The next IMEM_DATA acceptance replaces both before use. Pointer increment still uses sw_req_imem. |
| mimic_sm.v:15:29 | `2'd0 → 2'd1` | R | — | a | **E**. Every generated machine explicitly sets SM_ID to its index g. No chip instance uses the default. |
| mimic_sm.v:136:53 | `3'd5 → 3'd4` | R | — | a | **E**. Only SET count 5 changes arm. Both arms return 5. |
| mimic_sm.v:137:53 | `3'd5 → 3'd4` | R | 136:53 | a | **E**. Only side-set count 5 changes arm. Both arms return 5. |
| mimic_sm.v:141:53 | `5'd23 → 5'd22` | R | — | a | **E**. Only watchdog exponent 23 changes arm. The unchanged clamp and the raw field both give 23. |
| mimic_sm.v:201:33 | `1'b0 → 1'b1` | Retry | 184:33 | a | **E**. Adding 64 to e changes only bit 6. The wrap test and both mask bounds use bits 5..0. |
| mimic_sm.v:202:34 | `6'd32 → 6'd33` | Retry | 185:34 | a | **E**. All indices 0..31 compare below both 32 and 33. Both masks are all ones. |
| mimic_sm.v:409:35 | `5'd0 → 5'd1` | Retry | — | a | **E**. The PC uses jump_addr only for jump. JMP, OUT PC and MOV PC all supply their own address. |
| mimic_sm.v:409:49 | `1'b0 → 1'b1` | R | — | a | **E**. Only JMP reads take. All eight values of its three-bit condition assign take before jump uses it. |
| mimic_sm.v:409:62 | `1'b0 → 1'b1` | R | 382:62 | a | **E**. Only WAIT uses lvl and its case including default first selects IRQ or pin. |
| mimic_sm.v:484:65 | `3'd7 → 3'd6` | R | 457:65 | b | Window stuffing. With stuffing off the eighth one wraps the mutant from seven to zero. Enable STUFF=7 and issue another OUT. DBG_OSR 00ffffff → 007fffff. |
| mimic_sm.v:484:73 | `3'd7 → 3'd6` | Retry | — | b | Window stuffing. The eighth one now sets the saturated run to six. The same ninth OUT shifts instead of stuffing. DBG_OSR 00ffffff → 007fffff. |
| mimic_sm.v:499:25 | `3'd3 → 3'd2` | R | — | a | **E**. Plain case takes the first match. OUT Y (2) still loads Y before the duplicate empty arm. OUT NULL (3) now has no match, equivalent to its empty arm. The shift is outside this case. |
| mimic_sm.v:520:74 | `1'b1 → 1'b0` | R | 493:74 | a | **S**. Empty nonblocking PULL copies X and zeros the count. This alone excludes refill, the flag's sole reader. |
| mimic_sm.v:523:76 | `1'b1 → 1'b0` | Retry | 496:76 | a | **S**. Successful PULL zeros the count below the minimum threshold of one. The flag cannot further suppress refill. |
| mimic_sm.v:552:78 | `1'b1 → 1'b0` | Retry | 525:78 | a | **S**. MOV OSR zeros the count. Even encoded threshold zero means 32, so refill remains off. |
| mimic_sm.v:602:35 | `30'd0 → 30'd1` | M | 369:35 | a | **S**. Rotated bit 2 misses the two-bit Manchester flip mask even at wrap. No direction write is enabled. |
| mimic_sm.v:615:37 | `27'd0 → 27'd1` | M | 581:37 | a | **S**. Rotated bit 5 misses both side masks. Count saturates at five and count zero disables side-set. |
| mimic_sm.v:634:27 | `3'd0 → 3'd1` | R | 600:27 | a | **E**. The changed SET mask bit starts at 3 and can only shift left. CRC uses bits 2..0. |
| mimic_sm.v:635:27 | `3'd0 → 3'd1` | Retry | — | a | **E**. The changed SET value bit starts at 3 and can only shift left. CRC uses bits 2..0. |
| mimic_sm.v:638:27 | `3'd0 → 3'd1` | Retry | 604:27 | a | **E**. The changed side mask bit starts at 3 and can only shift left. CRC uses bits 2..0. |
| mimic_sm.v:639:27 | `3'd0 → 3'd1` | Retry | — | a | **E**. The changed side value bit starts at 3 and can only shift left. CRC uses bits 2..0. |
| mimic_sm.v:648:55 | `3'd3 → 3'd2` | M | 614:55 | b | Retention. A three-pin SET clears page bit 3 previously set by a four-pin SET. Page 9 → 1, SM_INSTR e029 → e021. |
| mimic_sm.v:648:73 | `3'd2 → 3'd3` | Retry | — | b | SET three. Three pins lose bit 2. Page 4 → 0, e022 → e021. |
| mimic_sm.v:648:91 | `3'd1 → 3'd0` | Retry | — | b | SET one. One pin gains bit 1. Page 0 → 2, e021 → e022. |
| mimic_sm.v:650:40 | `3'd4 → 3'd5` | Retry | — | b | SIDE five. Five data bits lose bit 4. Page 16 → 0, e022 → e021. |
| mimic_sm.v:650:61 | `3'd3 → 3'd2` | Retry | — | b | SIDE three. Optional enable leaks into bit 3. Page 0 → 8, e021 → e022. |
| mimic_sm.v:650:82 | `3'd2 → 3'd3` | Retry | — | b | SIDE three data. Three data bits lose bit 2. Page 4 → 0, e022 → e021. |
| mimic_sm.v:651:40 | `3'd1 → 3'd0` | R | 617:40 | b | Window side page. Optional enable leaks into bit 1. Page 0 → 2, e021 → e022. |
| mimic_sm.v:651:62 | `3'd0 → 3'd1` | Retry | 617:62 | b | Window side page. One data bit loses its only mask bit. No swap, e021 → 0000. |
| mimic_sm.v:814:13 | `if (active) → if (1'b1)` | Retry | 722:13 | a | **S**. Inactive final OSR and count equal their current values. Restart still has priority. |
| mimic_spi.v:142:22 | `3'b000 → 3'b1` | M | — | b* | Startup SCK. Start selected with SCK high. An early rise while deselected changes the next status samples e0 → 00. P proves equality on quiet startup. |
| mimic_spi.v:142:40 | `3'b111 → 3'b110` | M | 142:40 | b* | Window early select. CS low/high/low with SCK high on release admits an early rise. Command response 00 → e0. P covers quiet startup. |
| mimic_spi.v:142:59 | `2'b00 → 2'b1` | M | — | a | **P**. The MOSI reset sample shifts out before the first selected rise. |
| mimic_spi.v:142:75 | `6'd0 → 6'd1` | I | 142:75 | a | **P**. The DQ reset sample shifts out before a FIFO command can enable four-line input. |
| mimic_spi.v:143:22 | `1'b0 → 1'b1` | Retry | 143:22 | a | **P**. The apparent falling edge is deselected and the zero SCK samples clear sck_f immediately. |
| mimic_spi.v:143:38 | `1'b1 → 1'b0` | Retry | — | a | **P**. The two high CS samples agree, overriding the changed history bit before selection. |
| mimic_spi.v:143:53 | `4'd0 → 4'd1` | Retry | 143:53 | a | **P**. Only a disabled auxiliary output differs. MISO uses bit 3 and deselection reloads status. |
| mimic_spi.v:144:23 | `3'd0 → 3'd1` | Retry | 144:23 | a | **P**. The initial deselected clock zeros bitcnt before any accepted edge. |
| mimic_spi.v:144:59 | `1'b1 → 1'b0` | M | 144:59 | a | **P**. Deselection sets command mode before transfer. Address zero cannot enable four-line output. |
| mimic_spi.v:144:72 | `1'b0 → 1'b1` | Retry | 144:72 | a | **P**. Deselection clears rw before direction can affect a transfer. |
| mimic_spi.v:145:39 | `2'd0 → 2'd1` | Retry | — | a | **P**. Deselection resets bytecnt before any command or data transfer. |
| mimic_spi.v:145:55 | `32'd0 → 32'd1` | M | 145:55 | b* | Window short high. With filtering off, a one-clock final command high exposes stale bit 0 during read load. CTRL 0 → 1. P excludes the overlap. |
| mimic_spi.v:145:76 | `1'b0 → 1'b1` | M | — | a | **P**. The extra load captures zero CTRL at release, equal to reset rword. Loading issues no strobe. The startup proof checks the connected bus. |
| mimic_spi.v:146:25 | `8'd0 → 8'd1` | R | 146:25 | a | **P**. MISO has separate reset storage. Deselection reloads both paths from status before shifting. |
| mimic_spi.v:146:42 | `1'b0 → 1'b1` | M | 146:42 | a | **P/T**. The extra write of zero to CTRL sees disabled machines, no restart bits, no competing engine and no sequenced target. |
| mimic_spi.v:146:59 | `1'b0 → 1'b1` | Retry | 146:59 | a | **P/T**. A first read of CTRL has no side effect and displaces no engine operation. |
| mimic_spi.v:146:79 | `32'd0 → 32'd1` | Retry | 146:79 | a | **P**. No write at reset. Byte zero replaces all 32 bits by the first write strobe, including before any retry. |
| mimic_store.v:85:90 | `3'd4 → 3'd5` | Retry | 85:90 | a | **L**. F_LOOK remains distinct from all other labels. All outputs including memory requests agree for shared arbitrary memory replies. |
| mimic_store.v:148:91 | `10'd1 → 10'd0` | Retry | 140:91 | a | **T**. Only a running non-LOOK stream with no buffered word uses this comparison. The modulo-1024 distance to the end is then nonzero. |
| mimic_store.v:169:75 | `16'd0 → 16'd1` | D | 161:75 | a | **W**. E_WORD writes only IMEM_DATA. The word latch takes sw_data[15:0]. The engine supplies pointer and mask separately, suppresses host pointer increment and cannot decode another target. Bit 16 has no consumer. |
| mimic_store.v:180:30 | `- → +` | Retry | 172:30 | a | **E**. The widened one-hot seed adds high zeros. A left shift by pg_sm preserves the same four low eng_mask bits. |
| mimic_store.v:190:46 | `- → +` | D | 182:46 | a | **L**. Eight additional high zeros are discarded on assignment to the 32-bit PAGE_LOAD response. |
| mimic_store.v:208:21 | `1'b0 → 1'b1` | D | 200:21 | a | **B**. The macro clock still follows A_CLK. |
| mimic_store.v:208:58 | `1'b0 → 1'b1` | Retry | 200:58 | a | **B**. The memory enable still follows A_MEN. |
| mimic_store.v:208:77 | `1'b0 → 1'b1` | D | 200:77 | a | **B**. The write enable still follows A_WEN. |
| mimic_store.v:208:96 | `1'b0 → 1'b1` | D | 200:96 | a | **B**. The read enable still follows A_REN. |
| mimic_store.v:209:22 | `10'd0 → 10'd1` | Retry | 201:22 | a | **B**. The address still follows A_ADDR. |
| mimic_store.v:209:42 | `16'd0 → 16'd1` | D | 201:42 | a | **B**. The input word still follows A_DIN. |
| mimic_store.v:209:61 | `16'd0 → 16'd1` | D | 201:61 | a | **B**. The mask still follows A_BM. |
| mimic_store.v:217:14 | `if (m_ren) → if (1'b1)` | Retry | 209:14 | a | **T**. Forced true in the array only. Writes retain priority. An idle read leaves last_rd at F_NONE so all consumers use saved words. The next requested read replaces the array output before use. |
| mimic_store.v:245:14 | `5'd0 → 5'd1` | D | 237:14 | a | **E**. Every enabled iteration computes w5 from that machine's page pins, mask and value before both copies. Disabled iterations never read it. No other use. |
| mimic_store.v:339:22 | `16'd0 → 16'd1` | D | 326:22 | a | **L/T**. A first answer bypasses ans_q via m_dout. The same result replaces ans_q before delayed delivery. |
| mimic_store.v:339:97 | `1'b0 → 1'b1` | D | 326:97 | a | **T**. Only E_LOOK byte delivery uses ans_odd. E_LOOK requires ans_have, set only by f_look, which simultaneously captures rx_word[0]. Reset empties the answer slot. |
