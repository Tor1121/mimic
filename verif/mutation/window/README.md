# The 59 reported survivors on hw/window

At `15d4520`, **five faults change documented behavior**, including one
previously judged harmless. Two more can be seen at the pins with SPI
waveforms outside the timing rules. The other **52** have no program or
host effect in the four-machine chip with four words per FIFO. The table
uses **a** for equivalent and **b** for observable, counting even the two
out-of-spec witnesses (`b*`). With only the documented transactions,
the split is 54 and 5 under the startup and timing conditions below.

Of the last 13 faults, the original pin checks already caught SM 617:62.
It suppresses a page swap that the side-set check expects. SM 614:37
passed those checks because the SET test used three pins. The added
five-pin case exercises page bit 4. The other 11 are equivalent.

Two faults finished after the list of 57 was made (SM 496:76 and store
85:90). They were read afterwards, outside the review of the 57, and both
are equivalent: the first by proof S as it stood, the second by a
comparison added for it (L).

Run from the repository root with Icarus Verilog, SymbiYosys, Yosys, ABC
and Bitwuzla on PATH.

```sh
python3 verif/mutation/window/host.py
python3 verif/mutation/window/prove.py
```

The first command checks the unchanged chip through its pins, then uses
`mutate.planted` (the same edit as `mutate.py one`) in fresh temporary
copies. It requires each run to fail at its own check. The second runs 19
unbounded SymbiYosys proofs. C, S, P, T and L below refer to
`config.sv`, `sm.vh`, `spi.sv`, `store.vh` and `relabel.sv` in this directory.

The last column identifies the matching line in layer 8 of
`docs/verification.md`, checked against `d10c3ff` and, for the December 9
store results, `87396c5`. A dash means no direct match. Reset changes
below are single-bit flips. At SM 722 the tool emits two edits at one
place. The survivor forces true. Forcing false instead fails the initial
shifts check.

| Place | Change | Verdict | Reason or host check (clean → planted) | Layer 8 |
|---|---|---|---|---|
| mimic_cfg.v:52:22 | LATCH forced false | a | C. The flop captures at the end of setup, when go opens the latch on the same held data. Masked bits remain constant. | 52 |
| mimic_cfg.v:52:22 | LATCH forced true | a | C. The latch sees stable data through closing. Both reset polarities give the same Q as the flop, including inverted storage for reset-one bits. | 52 |
| mimic_core.v:346:53 | N_SM−1 → N_SM+1 | a | Two extra leading zeros on the one-hot seed. Left shift cannot move them down into the four retained bits. | 311 |
| mimic_core.v:354:31 | txnf padding 0 → 1 | a | Changes bit 4 above four TX flags. INTR takes only bits 3..0 of txnf_w, as does status via INTR. | 319 |
| mimic_core.v:395:35 | AND → OR | a | C. Global address equality excludes SM writes. A held global address repeats the last flop load with unchanged data. Reset address CTRL has no such decode. Latches use unchanged go. | 349 |
| mimic_core.v:495:17 | fstat default 0 → 1 | a | Loop iteration zero unconditionally replaces bit 0 with RXFULL for SM0. | 445 |
| mimic_crc.v:161:44 | N_SM−1 → N_SM+1 | a | The extra two zero MSBs of the seed stay above the four retained send bits on every left shift. | 161 |
| mimic_fifo.v:57:42 | AW+1 → AW−1 | a | The joined-TX arm is still unsigned zero. The narrower replication zero-extends to RX depth zero. | 57 |
| mimic_fifo.v:98:31 | TX count padding 0 → 1 | a | AW is 3. The changed bit is bit 4, discarded by the tx_cnt_w[3:0] slice. | 98 |
| mimic_mrx.v:54:21 | mid default 0 → 1 | a | IDLE never reads mid. The other arm assigns it from edge, seen and phase before both uses. The returned state excludes mid. | 54 |
| mimic_seq.v:51:25 | sw_setup reset 0 → 1 | a | C/P/T. Spurious setup then go address CTRL, outside sequenced state. Both busy clocks precede any request. No page, wait or FIFO action can start. | 48 |
| mimic_seq.v:53:25 | sw_addr reset 0 → 1 | a | C. No enable until acceptance replaces the address. FSTAT has no sequenced write. | 50 |
| mimic_seq.v:54:25 | sw_data reset 0 → 1 | a | C. Acceptance replaces data before setup, including before any join comparison or pages update. | 51 |
| mimic_seq.v:55:25 | iw_addr reset 0 → 1 | a | C. Mask starts empty. Every IMEM request captures pointer and mask together before enabling any word. | 52 |
| mimic_sm.v:136:53 | compare >5 → >4 | a | Only input 5 changes arm. Both arms give 5. The clamp output literal is intact. | 132 |
| mimic_sm.v:184:33 | count prefix 0 → 1 | a | Adds 64 to e. Only e[5:0] feeds run32, including its wrap decision. | 180 |
| mimic_sm.v:185:34 | ones(32) → ones(33) | a | Every loop index 0..31 is below both bounds. Both masks are all ones. | 181 |
| mimic_sm.v:369:35 | flip padding 0 → 1 | a | S. fl_go fixes width at two and excludes direction writes. Rotated bit 2 is outside that run even at wrap. | 365 |
| mimic_sm.v:382:62 | lvl default 0 → 1 | a | Only WAIT reads lvl. Its case including default assigns IRQ or pin first. | 378 |
| mimic_sm.v:457:65 | compare run ==7 → ==6 | b | **stuffing**. With stuffing off, eight ones wrap the mutant from 7 to 0. Enable STUFF=7 while still driving. The next OUT shifts instead of stuffing. DBG_OSR 00ffffff → 007fffff. | 453, verdict reversed |
| mimic_sm.v:493:74 | osr_written 1 → 0 | a | S. Nonblocking empty PULL copies X and zeros the count. Refill requires count ≥ threshold, always at least one. | 489 |
| mimic_sm.v:496:76 | osr_written 1 → 0 | a | S. A PULL that takes a word zeros the count as well. The flag's only reader is the refill condition, which S shows false whenever the flag is set, by the count alone. | 492 |
| mimic_sm.v:525:78 | osr_written 1 → 0 | a | S. MOV to OSR zeros the count too. Even threshold encoding zero means 32. No refill is possible. | 521 |
| mimic_sm.v:581:37 | side padding 0 → 1 | a | S. At most five active data bits. Rotated bit 5 misses both side masks. With zero count the masks are disabled even if subtraction wraps. | 577 |
| mimic_sm.v:600:27 | SET mask padding 0 → 1 | a | Bit 3 can only shift left. CRC uses cs_mask[2:0]. | 596 |
| mimic_sm.v:604:27 | side mask padding 0 → 1 | a | Bit 3 can only shift left. CRC uses cx_mask[2:0]. | 600 |
| mimic_sm.v:614:37 | SET count >4 → >5 | b | **SET high bit**. Count is capped at five, so bit 4 can never be written. SET PINS,16 with five pins at 27 loads page 0 instead of 16. SM_INSTR e022 → e021. | — |
| mimic_sm.v:614:55 | SET count >3 → >2 | b | **SET page**. With three pins at 27, SET PINS,8 now writes page bit 3. Page 0 → 8, SM_INSTR e021 → e022. | — |
| mimic_sm.v:617:40 | side width >1 → >0 | b | **side page**. One data bit plus optional enable at base 27. The enable leaks into page bit 1. Page 0 → 2, SM_INSTR e021 → e022. | — |
| mimic_sm.v:617:62 | side width !=0 → !=1 | b | **side page** already catches this. With one data bit the only mask bit disappears. No swap occurs, leaving reset IMEM instead of page 0. SM_INSTR e021 → 0000. Width zero would also gain a spurious bit. | — |
| mimic_sm.v:722:13 | active forced true | a | S. Inactive means no evaluation or refill. Both final OSR fields feed back their current values. Later restart still wins. | 706 |
| mimic_spi.v:142:40 | csn_s reset 111 → 110 | b* | **early select**. Low/high/low CS starting with SCK high on release creates an earlier accepted select. Only the mutant counts the rise. Command response 00 → e0. P covers a quiet start. | 88, analogous two-stage CS |
| mimic_spi.v:142:75 | dq_s reset 0 → 1 | a | P. The sample shifts out in two clocks. Four-line input is gated until after a FIFO command. | — |
| mimic_spi.v:143:22 | sck_f reset 0 → 1 | a | P. The two clean SCK samples are zero on release. The apparent fall occurs while deselected and sck_f immediately clears. | — |
| mimic_spi.v:143:53 | rd_q reset 0 → 1 | a | P. Only auxiliary output bit 0 differs. MISO uses bit 3. The pad mux hides the low bits while deselected, and the first clock reloads rd_q from status. | — |
| mimic_spi.v:144:23 | bitcnt reset 0 → 1 | a | P. First deselected clock clears bitcnt before any accepted edge. | 89 |
| mimic_spi.v:144:59 | is_cmd reset 1 → 0 | a | P. First deselected clock sets command mode. Address zero cannot enable four-line output. | 89 |
| mimic_spi.v:144:72 | rw reset 0 → 1 | a | P. Reset starts in command mode with CS inactive. The first deselected clock clears rw before any direction-dependent transfer. | 89 |
| mimic_spi.v:145:55 | rword reset 0 → 1 | b* | **short high**. Disable filtering before the first read. A one-clock final command high loads stale bit 0 into tx_shift on the same edge as rword capture. CTRL reply 0 → 1. P excludes this overlap. | 90 |
| mimic_spi.v:146:25 | tx_shift reset 0 → 1 | a | P. rd_q resets separately and deselection loads status into both paths before shifting. | 91 |
| mimic_spi.v:146:42 | bus_we reset 0 → 1 | a | P/T. First edge writes zero to CTRL. Enables already zero, no restart bits, no competing engine or sequenced target. | 91 |
| mimic_spi.v:146:59 | bus_re reset 0 → 1 | a | P/T. First edge reads CTRL, which has no read side effect. No store operation can be displaced. | 91 |
| mimic_spi.v:146:79 | bus_wdata reset 0 → 1 | a | P. No write strobe at reset. Byte zero of a write replaces all 32 bits before or with the first strobe. A deferred write can only follow that strobe. | 91 |
| mimic_store.v:85:90 | F_LOOK label 4 → 5 | a | L. The label only names whose word the memory is giving out. It is stored in three bits and compared for equality with the five labels, and 5 is still different from the other four. | — |
| mimic_store.v:140:91 | rx_left ≥1 → ≥0 | a | T. Only a running non-LOOK stream with no buffered word uses this arm. Its address differs from its end, so even modulo 1024 the distance is nonzero. | 101 |
| mimic_store.v:161:75 | page word prefix 0 → 1 | a | E_WORD addresses only IMEM_DATA. The selected memory receives sw_data[15:0]. Bit 16 cannot change pointer, mask or any other register. | 120 |
| mimic_store.v:172:30 | N_SM−1 → N_SM+1 | a | Two extra leading zeros on the one-hot seed. Left shift by pg_sm preserves the same four low bits assigned to eng_mask. | 129 |
| mimic_store.v:182:46 | 32−N_SM → 32+N_SM | a | The PAGE_LOAD reply grows from 32 to 40 bits. Assignment drops eight leading zeros, retaining four pending-or-held flags and 28 zeros. | 139 |
| mimic_store.v:200:21 | BIST_CLK 0 → 1 | a | BIST_EN stays low. The macro clock mux selects A_CLK. | 155 |
| mimic_store.v:200:58 | BIST_MEN 0 → 1 | a | BIST_EN stays low. The memory enable mux selects A_MEN. | 155 |
| mimic_store.v:200:77 | BIST_WEN 0 → 1 | a | BIST_EN stays low. The write mux selects A_WEN. | 155 |
| mimic_store.v:200:96 | BIST_REN 0 → 1 | a | BIST_EN stays low. The read enable mux selects A_REN. | 155 |
| mimic_store.v:201:22 | BIST_ADDR 0 → 1 | a | BIST_EN stays low. The address mux selects A_ADDR. | 156 |
| mimic_store.v:201:42 | BIST_DIN 0 → 1 | a | BIST_EN stays low. The data mux selects A_DIN. | 156 |
| mimic_store.v:201:61 | BIST_BM 0 → 1 | a | BIST_EN stays low. The mask mux selects A_BM. | 156 |
| mimic_store.v:209:14 | m_ren guard forced true | a | T. Writes still take priority. An extra idle read leaves last_rd at F_NONE, so all four consumers use saved words. The next requested read replaces the array output before use. | 164 |
| mimic_store.v:237:14 | w5 default 0 → 1 | a | Each enabled loop iteration recomputes w5 before copying it into page pins and pending page. Disabled iterations never consume it. | 189 |
| mimic_store.v:326:22 | ans_q reset 0 → 1 | a | T. No answer before f_look. Its result comes straight from m_dout while last_rd is F_LOOK, then ans_q holds that result if delivery waits. | — |
| mimic_store.v:326:97 | ans_odd reset 0 → 1 | a | T. Only a byte answer uses this selector. Every E_LOOK needs ans_have, set only by f_look, which captures rx_word[0] at the same time. | — |

## Proof scope

- C compares each sequencer mutant to the original. For arbitrary requests
  after the first two clocks, IMEM qualification follows address 0x10.
  It also compares the RTL latch and flop for an arbitrary decode, data
  bit and both reset values, and compares normal and repeated global
  loads. This is clock-level equivalence. It relies on the source's
  paired setup/go decodes and the sequencer holding data through go.
- S checks the mask and OSR implications in the actual state machine.
  T checks the nonzero stream distance, memory read selection, answer
  freshness and the store's first two clocks. T allows a
  CTRL access at release, then no host strobe on the second clock.
  S and T use induction with properties inserted only in temporary copies.
- P compares each SPI mutant with the original using shared arbitrary
  inputs. It compares MISO, auxiliary output enable and bus address on
  every active clock. It compares auxiliary data whenever enabled and
  after the first clock, and write data from the first write on either
  side onward, including any retry. A strobe difference is allowed only
  on the first zero-data CTRL cycle. It proves
  the original issues no strobe in the first three active clocks.
  Only the CS case requires SCK low until two CS samples agree (reset
  history high), with reset filter and status through pipeline settling.
  Only the rword case excludes a recognized falling edge during load_read.
  Normal mode 0 startup and four clocks per read half-cycle provide this
  margin. The two exceptional waveforms are regression witnesses for
  RTL pin inputs, not promises about unsupported SPI operation.
- L compares the store with the relabelled store for shared arbitrary
  inputs. The word from the memory is cut out of both copies and made one
  shared arbitrary input. Every output must agree on every clock after
  reset, including the write enable, read enable, address and data lines
  to the memory, so the two memories receive the same writes. Planting
  store 255:17 instead makes the same comparison fail.
- The SRAM cases follow the BIST muxes in the process model
  `RM_IHPSG13_1P_core_behavioral_bm_bist.v`. The ordinary array build
  omits those connections entirely.

## Not checked

No full campaign rerun. Only the 59 reported survivors were reviewed
among the 1,817 candidates listed at this revision. No multi-fault runs,
reduced machine or FIFO sizes, cell timing, gate-level simulation, macro
simulation or silicon tests.
