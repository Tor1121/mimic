# Which tests catch changes to the ISA?

> **A record of December 12 and 13, kept as it was written,** by a second
> AI tool. Line numbers are those of `docs/isa.md` at commit `996ecfe`; the
> page has changed since, partly because of this audit. Two of its verdicts
> have been acted on, one of them not as it advised. The page now says what
> the words of `irq prev` and `irq next` do, as advised. The three reserved
> fields were put to a real RP2040 before anything was changed
> (`verif/silicon/pio_reserved.py`, December 13): for IN and MOV with
> source 4 the chip already does what the RP2040 does, and for MOV with
> operation 3 the RP2040 does something else again, so they were not made
> no-ops; `docs/isa.md` gives the table.

At `996ecfe`, existing tests caught **161 of 192** distinct changes. [The new tests](test_isa_claims.py) caught the remaining **31** and passed against the unchanged Python model. Some statements reuse an experiment. I also replayed all 61 distinct tests named in the existing column on a clean copy. All 61 passed. The [counterexamples](#counterexamples) are observations on the original model and are outside those totals.

[Words and fields](#words-and-fields) · [Instruction table](#the-nine-instructions) · [Ticks](#what-a-tick-does) · [Names](#names) · [OUT](#out-at-a-word-boundary) · [Extensions](#differences-from-the-rp2040) · [Defined behaviour](#defined-behaviour) · [Encoding verdicts](#encoding-verdicts) · [Limits](#limits)

## Reading the tables

The quotations and table entries come from [the instruction set](../../docs/isa.md). The rows below each quotation separate independent effects, operands and boundary cases. The comparison table uses the Mimic column. Each failure is evidence for the specific change in its row. Two timing examples illustrate the distinction. The bridge waveform caught an OUT that consumed the first word a tick early. The Manchester example still passed after the host delay was removed.

- I used separate scratch copies of the same revision. Each run changed one behaviour in `sw/mimic/model.py` unless the row names the assembler or the store model. Existing test files stayed unchanged. The assembler comparisons used the supplied `pioasm` and example sources.
- I collected `sw/tests` with pytest 8.4.2 and ran it in four groups with probes recording instructions and relevant events per test. I then ran focused tests first with `-x` on each changed copy. **First** means the first observed pytest failure in those runs. The order varies by change. The existing column gives a node ID relative to `sw/tests`. The last column is relative to `test_isa_claims.py`.
- For surviving changes I used the recorded inputs to skip tests that never reached the changed case. For example, a change to MOV EXEC only needs replays of tests executing that destination. I also checked the model subprocesses used by the DMX and web tests. **No test fails** means no additional failure among the runnable existing tests under this selection. Timeouts imposed by the runner and pre-existing failures do not count. An exception raised by a test's own timeout does count.
- To reproduce one cell, make its change in a clean copy, then from `sw` run `python -m pytest -xv 'tests/<node ID>'`. For a gap, run the named new test on both versions. Some tests need `PIOASM`, `PIO_EXAMPLES`, `PIO_THIRD_PARTY`, MicroPython or sigrok.

## Words and fields

[L5–9](../../docs/isa.md?plain=1#L5-L9)

> **In short.** A state machine understands nine instructions. Each is one 16-bit word and takes exactly one tick, which is why timing a protocol is counting instructions. The set is the Raspberry Pi Pico's (PIO), unchanged, so a program assembled for a Pico is the same sixteen-bit words here.

The nine instruction forms are covered separately below. PUSH and PULL share an opcode. One tick here means one evaluation before any stall, retry or delay. The examples below also test the binary encoding of particular instructions.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Drop bit 15 when loading instruction RAM. | `test_model_programs.py::test_uart_tx_waveform` | — |
| Insert one idle tick after each ordinary completion. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| `asm.py` · Swap bits 0 and 1 of each assembled argument. | `test_asm_vs_pioasm.py::test_matches_pioasm[bridge]` | — |

[L13–14](../../docs/isa.md?plain=1#L13-L14)

> Assemble with the unmodified `pioasm` or with `mimic-asm` (`sw/mimic/asm.py`), which is checked word for word against `pioasm`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| `asm.py` · Swap bits 0 and 1 of each assembled argument. | `test_asm_vs_pioasm.py::test_matches_pioasm[bridge]` | — |

[L21–32](../../docs/isa.md?plain=1#L21-L32)

> Every instruction has three parts: `opcode[15:13] | delay/side-set[12:8] | argument[7:0]`. The **opcode** says which of the instructions it is. The **argument** says what to act on: a pin, a register, a count, an address. The **delay/side-set** field does two small jobs that would otherwise cost extra instructions.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Read bits 11..7 as delay/side-set. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| Decode SET as MOV. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |
| Drop argument bit 0. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |

[L32–34](../../docs/isa.md?plain=1#L32-L34)

> *Delay* is a number of ticks to do nothing after the instruction, which is how `out pins, 1 [6]` holds a bit for seven ticks.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Omit delay on OUT PINS, including [6]. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |
| Load five delay ticks for OUT PINS, 1 [6] instead of six. | **no test fails** | `test_out_holds_a_bit_for_seven_ticks` |

[L34–36](../../docs/isa.md?plain=1#L34-L36)

> *Side-set* writes up to five pins at the same time as the instruction runs, which is how a program moves a clock line while it shifts data.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Omit side-set during OUT. | `test_model_programs.py::test_spi_loopback` | — |
| Suppress side-set when SIDESET_COUNT is five. | **no test fails** | `test_five_side_set_bits_and_no_delay[5]` |

[L36–38](../../docs/isa.md?plain=1#L36-L38)

> The five bits are shared: `PINCTRL.SIDESET_COUNT` says how many are side-set data (the first of them an enable bit if `EXECCTRL.SIDE_EN`), and the rest is the delay.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Include the lowest side-set bit in the delay. | `test_demos.py::test_a_waveform_file_is_written[bridge]` | — |
| Apply optional side-set even with enable clear. | `test_model_programs.py::test_uart_tx_waveform` | — |

[L40–42](../../docs/isa.md?plain=1#L40-L42)

> Example: `jmp x-- bitloop [6]` at address 3, with `bitloop` at address 2, is opcode 000, delay 6, condition `x--` (010) and address 2: `000 00110 010 00010` = 0x0642.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| `asm.py` · Encode X-- as Y-- (0x0682 for this example). | `test_asm_vs_pioasm.py::test_matches_pioasm[bridge]` | — |
| Decode 0x0642 as jumping to 3 instead of 2. | `test_model_programs.py::test_uart_tx_waveform` | — |

## The nine instructions

[L46](../../docs/isa.md?plain=1#L46)

> 000 · `jmp cond, addr` · cond[7:5] addr[4:0] — Jump if: always, `!x`, `x--`, `!y`, `y--`, `x!=y`, `pin`, `!osre`. The `--` forms decrement whether or not they jump.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Invert the branch decision for always. | `test_defined_behaviour.py::test_rule3_pull_is_a_barrier_after_background_refill` | — |
| Invert the branch decision for !x. | `test_demos.py::test_a_waveform_file_is_written[bridge]` | — |
| Invert the branch decision for x--. | `test_defined_behaviour.py::test_rule4_nonblocking_push_to_full_fifo_drops_and_flags` | — |
| Invert the branch decision for !y. | `test_demos.py::test_a_waveform_file_is_written[bridge]` | — |
| Invert the branch decision for y--. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |
| Invert the branch decision for x!=y. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |
| Invert the branch decision for pin. | `test_model_programs.py::test_uart_loopback_tx_to_rx` | — |
| Invert the branch decision for !osre. | `test_demos.py::test_a_waveform_file_is_written[clone]` | — |
| Skip X decrement on untaken branch. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |
| Skip X decrement on taken branch. | `test_defined_behaviour.py::test_rule4_nonblocking_push_to_full_fifo_drops_and_flags` | — |
| Skip Y decrement on untaken branch. | `test_official_examples.py::test_quadrature_encoder_beside_another_program` | — |
| Skip Y decrement on taken branch. | `test_demos.py::test_a_waveform_file_is_written[bridge]` | — |

[L47](../../docs/isa.md?plain=1#L47)

> 001 · `wait pol src idx` · pol[7] src[6:5] idx[4:0] — Stall until a pin or IRQ flag equals `pol`. Sources: `gpio` (absolute pin), `pin` (relative to IN base), `irq`, `jmppin` (JMP pin + 0..3). `wait 1 irq` clears the flag when it sees it.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Always wait for high. | `test_model_programs.py::test_uart_loopback_tx_to_rx` | — |
| Sample the next GPIO. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| Ignore IN_BASE. | `test_model_programs.py::test_uart_loopback_tx_to_rx` | — |
| Read every IRQ as low. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |
| Ignore the JMP pin offset. | **no test fails** | `test_wait_jmppin_offset[1]` |
| Leave a satisfied high IRQ set. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |

[L48](../../docs/isa.md?plain=1#L48)

> 010 · `in src, n` · src[7:5] n[4:0] — Shift n bits (1..32) from `pins`, `x`, `y`, `null`, `status`, `isr` or `osr` into the ISR.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Complement the selected pin bits. | `test_defined_behaviour.py::test_rule1_in_autopush_with_rx_full_runs_again` | — |
| Complement the selected X bits. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |
| Complement the selected Y bits. | `test_defined_behaviour.py::test_rule1_bits_already_shifted_in_are_kept_while_the_in_waits` | — |
| Complement the selected null bits. | `test_silicon.py::test_an_in_that_waits_for_room_is_as_on_an_rp2040[1-last_byte-0-1]` | — |
| Complement the selected status bits. | **no test fails** | `test_in_status_and_isr` |
| Complement the selected ISR bits. | **no test fails** | `test_in_status_and_isr` |
| Complement the selected OSR bits. | `test_official_examples_more.py::test_apa102_rgb555_frames` | — |
| Shift two bits for count 1. | `test_model_programs.py::test_spi_loopback` | — |
| Shift 31 bits for encoded count 0. | `test_silicon.py::test_an_in_that_waits_for_room_is_as_on_an_rp2040[1-whole_word-0-1]` | — |

[L49](../../docs/isa.md?plain=1#L49)

> 011 · `out dst, n` · dst[7:5] n[4:0] — Shift n bits out of the OSR to `pins`, `x`, `y`, `null`, `pindirs`, `pc`, `isr` or `exec`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Discard shifted data instead of writing pins. | `test_model_programs.py::test_spi_loopback` | — |
| Discard shifted data instead of writing X. | `test_defined_behaviour.py::test_rule2_out_with_empty_osr_waits_for_the_refill` | — |
| Discard shifted data instead of writing Y. | `test_defined_behaviour.py::test_rule2_out_with_empty_osr_waits_for_the_refill` | — |
| Write OUT NULL data into X. | `test_spi_target.py::test_bytes_both_ways` | — |
| Discard shifted data instead of writing pindirs. | `test_demos.py::test_a_waveform_file_is_written[clone]` | — |
| Discard shifted data instead of writing PC. | `test_sigrok.py::test_swd` | — |
| Discard shifted data instead of writing ISR. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Discard shifted data instead of writing EXEC. | `test_i2c.py::test_start_and_stop_are_as_long_as_the_program_makes_them` | — |
| Shift two bits for count 1. | `test_model_programs.py::test_uart_tx_waveform` | — |
| Shift 31 bits for encoded count 0. | `test_defined_behaviour.py::test_rule2_out_with_empty_osr_waits_for_the_refill` | — |

[L50](../../docs/isa.md?plain=1#L50)

> 100 · `push [iffull] [block|noblock]` · 0, iffull[6], block[5] — ISR to RX FIFO, clear ISR.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Enqueue zero on successful PUSH. | `test_model_programs.py::test_stall_watchdog_vectors_out_of_a_dead_wait` | — |
| Retain the ISR and its count on successful PUSH. | `test_dali_rx.py::test_commands_arrive` | — |
| Ignore IFFULL. | **no test fails** | `test_push_iffull_checks_the_threshold` |
| Use nonblocking behavior even with BLOCK set. | `test_model_programs.py::test_each_machine_has_its_own_program_memory` | — |

[L51](../../docs/isa.md?plain=1#L51)

> 100 · `pull [ifempty] [block|noblock]` · 1, ifempty[6], block[5] — TX FIFO to OSR.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Load zero on successful PULL. | `test_defined_behaviour.py::test_rule3_pull_replaces_a_partly_used_osr` | — |
| Ignore IFEMPTY. | `test_official_examples_more.py::test_apa102_rgb555_frames` | — |
| Use nonblocking behavior even with BLOCK set. | `test_model_programs.py::test_uart_tx_waveform` | — |

[L52](../../docs/isa.md?plain=1#L52)

> 101 · `mov dst, [!|::]src` · dst[7:5] op[4:3] src[2:0] — Copy, optionally inverted or bit-reversed. Destinations: `pins`, `x`, `y`, `pindirs`, `exec`, `pc`, `isr`, `osr`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Replace copy with inversion. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |
| Replace inversion with a plain copy. | `test_demos.py::test_a_waveform_file_is_written[clone]` | — |
| Replace bit reversal with a plain copy. | `test_demos.py::test_a_waveform_file_is_written[clone]` | — |
| Suppress MOV to pins. | `test_official_examples.py::test_ws2812_parallel` | — |
| Suppress MOV to X. | `test_model_programs.py::test_fifo_join_gives_eight_deep_tx` | — |
| Suppress MOV to Y. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |
| Suppress MOV to pindirs. | `test_store_lookup.py::test_the_program_memory_of_an_mcs48[1-8049]` | — |
| Suppress MOV to EXEC. | **no test fails** | `test_exec_uses_only_the_inner_delay[mov exec, x]` |
| Suppress MOV to PC. | `test_official_examples.py::test_quadrature_encoder_beside_another_program` | — |
| Suppress MOV to ISR. | `test_model_programs.py::test_stall_watchdog_vectors_out_of_a_dead_wait` | — |
| Suppress MOV to OSR. | `test_demos.py::test_a_waveform_file_is_written[can]` | — |

[L53](../../docs/isa.md?plain=1#L53)

> 110 · `irq [set|wait|clear] n [rel]` · clr[6] wait[5] idx[4:0] — Set or clear a flag; `wait` stalls until it is cleared again. `rel` adds the machine number to the two low bits.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Drop flag sets. | `test_defined_behaviour.py::test_rule5_irq_set_wins_over_clear_in_the_same_cycle` | — |
| Drop flag clears. | `test_demos.py::test_a_waveform_file_is_written[clone]` | — |
| Complete IRQ WAIT immediately. | `test_i2c_target.py::test_another_address_is_left_alone` | — |
| Repeat the stall even after the flag is cleared. | `test_third_party.py::test_pico_pio_usb_full_speed_packet_sent_and_received` | — |
| Ignore the machine number for relative IRQ. | `test_i2c_target.py::test_another_address_is_left_alone` | — |
| Allow the two-bit relative index to carry into bit 2. | **no test fails** | `test_relative_irq_wraps_within_its_group` |

[L54](../../docs/isa.md?plain=1#L54)

> 111 · `set dst, value` · dst[7:5] value[4:0] — Write a 5-bit constant to `pins`, `x`, `y` or `pindirs`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Truncate SET immediates to four bits. | `test_defined_behaviour.py::test_rule1_bits_already_shifted_in_are_kept_while_the_in_waits` | — |
| Flip bit 0 of the constant for pins. | `test_defined_behaviour.py::test_rule7_set_count_above_five_is_clamped` | — |
| Flip bit 0 of the constant for X. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |
| Flip bit 0 of the constant for Y. | `test_defined_behaviour.py::test_rule1_bits_already_shifted_in_are_kept_while_the_in_waits` | — |
| Flip bit 0 of the constant for pindirs. | `test_model_programs.py::test_spi_loopback` | — |

[L56](../../docs/isa.md?plain=1#L56)

> `nop` is `mov y, y`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| `asm.py` · Assemble NOP as MOV X,X. | `test_asm_vs_pioasm.py::test_matches_pioasm[dali]` | — |

## What a tick does

[L60](../../docs/isa.md?plain=1#L60)

> If the delay counter is non-zero: count it down. Nothing else happens.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Count down by two, saturating at zero. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| Advance PC during delay. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |

[L61–63](../../docs/isa.md?plain=1#L61-L63)

> Otherwise evaluate the instruction at the program counter (or a pending EXEC'd instruction). Side-set is applied on every tick the instruction is evaluated, including ticks on which it stalls.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Fetch the next address instead of PC. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |
| Skip pending non-host EXEC words. | `test_i2c.py::test_start_and_stop_are_as_long_as_the_program_makes_them` | — |
| Omit side-set during OUT. | `test_model_programs.py::test_spi_loopback` | — |
| Omit side-set on stalls. | `test_model_programs.py::test_uart_tx_waveform` | — |

[L64–67](../../docs/isa.md?plain=1#L64-L67)

> If it stalls, the program counter does not move and it is evaluated again on the next tick. If it completes, the delay counter is loaded and the program counter advances (to the jump target, to `WRAP_BOTTOM` if it was at `WRAP_TOP`, else by one).

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Increment the PC on a stall. | `test_defined_behaviour.py::test_rule2_out_with_empty_osr_waits_for_the_refill` | — |
| Wait an extra tick before retrying. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| Never load delay. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| Jump one word too far. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |
| Ignore WRAP_TOP. | `test_demos.py::test_a_waveform_file_is_written[bridge]` | — |
| Step by two below WRAP_TOP. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |

[L68–69](../../docs/isa.md?plain=1#L68-L69)

> With autopull enabled, an empty OSR is refilled from the TX FIFO at the end of any tick, including delay and stalled ticks.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Disable background refill on all ticks. | `test_defined_behaviour.py::test_rule2_out_with_empty_osr_waits_for_the_refill` | — |
| Disable background refill on delay ticks. | **no test fails** | `test_autopull_during_delay` |
| Disable background refill on stall ticks. | `test_defined_behaviour.py::test_rule2_out_with_empty_osr_waits_for_the_refill` | — |

## Names

[L78–80](../../docs/isa.md?plain=1#L78-L80)

> A label, a `.define` name or a program name must not be one of the assembler's own words. Capitals make no difference: `Next` is `next`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| `asm.py` · Accept next as a label name. | `test_asm_vs_pioasm.py::test_the_assembler_s_own_words_are_refused_as_names` | — |
| `asm.py` · Accept next as a .define name. | `test_asm_vs_pioasm.py::test_the_assembler_s_own_words_are_refused_as_names` | — |
| `asm.py` · Accept next as a program name. | `test_asm_vs_pioasm.py::test_the_assembler_s_own_words_are_refused_as_names` | — |
| `asm.py` · Treat `Next` as an identifier. | `test_asm_vs_pioasm.py::test_the_assembler_s_own_words_are_refused_as_names` | — |

[L82–84](../../docs/isa.md?plain=1#L82-L84)

> Example: a label `next:` is refused with `'next' cannot be used as a label: it is one of the assembler's own words`. Call it `again:` and the program assembles.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| `asm.py` · Remove the keyword explanation for labels. | `test_asm_vs_pioasm.py::test_the_assembler_s_own_words_are_refused_as_names` | — |
| `asm.py` · Reserve again. | `test_asm_vs_pioasm.py::test_matches_pioasm[can]` | — |

[L86–98](../../docs/isa.md?plain=1#L86-L98)

> The official `pioasm` (pico-sdk 2.3.1) refuses every one of these words as a label, as a `.define` name and as a program name, and `mimic-asm` does the same.

The existing keyword test iterates the keyword set. Changing the set itself probes whether the separately printed list of 55 words is protected. The external assembler was left intact.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| `asm.py` · Remove next from the keyword set itself. | `test_docs.py::test_the_words_that_cannot_be_names_are_the_assembler_s` | — |

## OUT at a word boundary

[L100–104](../../docs/isa.md?plain=1#L100-L104)

> An `out` never reaches into the next FIFO word. The OSR holds one word from the TX FIFO at a time, and an `out` takes its bits from that one word only. If it asks for more bits than the word has left, it gets the bits that are left and zeros for the rest.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Borrow the missing low bits from the next TX word on a left overrun. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Borrow the missing high bits from the next TX word on a right overrun. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Pad an overrun with ones. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |

[L104–106](../../docs/isa.md?plain=1#L104-L106)

> The next word is not touched: the OSR then counts as empty, autopull refills it, and the following `out` starts at the first bit of the new word.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Keep the old count on refill after a word overrun. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Shift the new word by one bit on refill after an overrun. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |

[L108–115](../../docs/isa.md?plain=1#L108-L115)

> Example: shift left, autopull at 32 bits, the FIFO holding 0x12345678 and then 0x9ABCDEF0.
>
> - `out x, 24` — X = 0x123456 — the first 24 bits; 8 are left
> - `out y, 16` — Y = 0x7800 — the 8 bits left, then 8 zeros. Not 0x789A
> - `out isr, 8` — ISR = 0x9A — the first 8 bits of the second word

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Toggle bit 0 of the left-shifted 24-bit result. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Toggle bit 0 of the left-shifted 16-bit result. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Toggle bit 0 of the left-shifted 8-bit result. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |

[L117](../../docs/isa.md?plain=1#L117)

> Shifting right, the same program gives 0x345678, 0x0012 and 0xF0.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Toggle bit 0 of the right-shifted 24-bit result. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Toggle bit 0 of the right-shifted 16-bit result. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Toggle bit 0 of the right-shifted 8-bit result. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |

[L119–120](../../docs/isa.md?plain=1#L119-L120)

> So a field must lie inside one word. A driver that sends fields of mixed lengths should start a new word wherever the next field would not fit.

The first sentence follows from the one-word limit. The second is advice for a driver.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Borrow the missing low bits from the next TX word on a left overrun. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |
| Borrow the missing high bits from the next TX word on a right overrun. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |

[L124–126](../../docs/isa.md?plain=1#L124-L126)

> **A threshold below 32.** The OSR still holds all 32 bits of the word. An `out` that runs past the threshold takes the word's own bits beyond it, not zeros, and the refill comes after that `out`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Clear bits outside a short threshold at refill. | `test_defined_behaviour.py::test_an_out_past_a_threshold_below_32_takes_the_word_s_own_bits` | — |
| Zero the portion past a short threshold. | `test_defined_behaviour.py::test_an_out_past_a_threshold_below_32_takes_the_word_s_own_bits` | — |
| Skip end-of-tick refill when OUT runs past a short threshold. | **no test fails** | `test_refill_on_the_tick_that_crosses_a_short_threshold` |

[L127–128](../../docs/isa.md?plain=1#L127-L128)

> **Without autopull** the zeros are the same, and nothing is refilled until a `pull`.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Set a padding bit when OUT overruns a word with autopull off. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_without_autopull_refills_nothing` | — |
| Refill after exhaustion even with autopull off. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_without_autopull_refills_nothing` | — |

[L130–131](../../docs/isa.md?plain=1#L130-L131)

> This is what the Pico's datasheet describes (the OSR shifts zeros in, and its counter stops at the threshold).

The counter statement describes the Pico. See the measured model count below. Lines 132–133 refer to the existing example test, identified above.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Pad an overrun with ones. | `test_defined_behaviour.py::test_an_out_past_the_end_of_a_word_gets_zeros_not_the_next_word` | — |

## Differences from the RP2040

[L139](../../docs/isa.md?plain=1#L139)

> Instruction memory — 32 words for each machine; a load can go to several machines at once

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Alias all machines to one RAM. | `test_model_programs.py::test_each_machine_has_its_own_program_memory` | — |
| Wrap the write pointer after word 15. | `test_model_programs.py::test_a_program_can_be_read_back_through_its_machine` | — |
| Load only the lowest selected machine. | `test_model_programs.py::test_one_load_can_go_to_every_machine` | — |

[L140](../../docs/isa.md?plain=1#L140)

> Pins — 0..7 bidirectional, 8..15 input/output pairs, 16..23 read the IRQ flags, 24..26 are the CRC unit's (they read 0 until a machine attached to it enables it), 27 is "the pair is driven" if `CODER_CTRL.PAIR_EN` is set, 28..31 read 0. Written with `set pins` or side-set from base 27, pins 27..31 name a page of the store for a machine with `EXTCTRL.PAGES` (`docs/registers.md`, "The store")

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Disable output enables on the eight bidirectional pins. | `test_model_programs.py::test_uart_tx_waveform` | — |
| Ignore external pins 0..7. | `test_defined_behaviour.py::test_rule1_in_autopush_with_rx_full_runs_again` | — |
| Ignore inputs 8..15. | `test_silicon.py::test_an_in_that_waits_for_room_is_as_on_an_rp2040[1-whole_word-1-0]` | — |
| Suppress output bits 8..15. | `test_store.py::test_a_program_goes_on_in_another_page_by_itself` | — |
| Disconnect IRQ flags from pins 16..23. | `test_i2c_target.py::test_write_then_read_without_a_stop_between` | — |
| Drive pin 24 high when CRC is off. | `test_crc.py::test_only_attached_machines_and_only_one_bit_shifts` | — |
| Allow unattached SET to control CRC. | `test_crc.py::test_only_attached_machines_and_only_one_bit_shifts` | — |
| Force pair indication low. | `test_ethernet_rx.py::test_a_frame_arrives[60]` | — |
| Tie pins 28..31 high. | `test_crc.py::test_only_attached_machines_and_only_one_bit_shifts` | — |
| `store.py` · Ignore SET PINS page requests. | `test_store.py::test_a_program_goes_on_in_another_page_by_itself` | — |
| `store.py` · Ignore side-set page requests. | **no test fails** | `test_side_set_selects_a_store_page` |
| `store.py` · Accept page requests without PAGES. | `test_store.py::test_the_other_machines_do_not_notice_a_swap` | — |

[L141](../../docs/isa.md?plain=1#L141)

> `mov pindirs, src`, `wait pol jmppin` — supported

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Suppress MOV to pindirs. | `test_store_lookup.py::test_the_program_memory_of_an_mcs48[1-8049]` | — |
| Ignore the JMP pin offset. | **no test fails** | `test_wait_jmppin_offset[1]` |

[L142](../../docs/isa.md?plain=1#L142)

> Stall watchdog — `EXTCTRL.WDT_*`

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Disable the stall watchdog. | `test_model_programs.py::test_stall_watchdog_vectors_out_of_a_dead_wait` | — |

[L143](../../docs/isa.md?plain=1#L143)

> Staying in step with a transmitter that has its own clock — `EXTCTRL.EDGESYNC`: the clock divider restarts on every edge of the first IN pin; a two-instruction receive loop then holds hundreds of bits at a few percent of clock difference

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Ignore first-IN edges. | `test_edgesync.py::test_a_two_instruction_loop_follows_a_transmitter_with_another_clock[5--0.03]` | — |

[L144](../../docs/isa.md?plain=1#L144)

> NRZI and bit stuffing — `EXTCTRL.CODER`: done on the machine's one-bit shifts; a stuff bit is one uncounted turn of the bit loop

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Disable coding on one-bit OUT PINS. | `test_coder.py::test_transmit_is_nrzi_with_stuff_bits_and_the_loop_count_holds[0]` | — |
| Disable coding on one-bit IN PINS. | `test_coder.py::test_receive_undoes_it_with_a_clock_that_is_off[0--0.01]` | — |
| Count a stuff turn as a normal loop turn. | `test_coder.py::test_transmit_is_nrzi_with_stuff_bits_and_the_loop_count_holds[0]` | — |

[L145](../../docs/isa.md?plain=1#L145)

> CRC of what a program shifts — `EXTCTRL.CRC`: one shared bit-serial unit, any width to 32, driven and read through pins 24..26 (`docs/registers.md`)

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Truncate the serial CRC register to 16 bits. | `test_crc.py::test_published_check_values[CRC-32]` | — |
| Skip serial feedback. | `test_crc.py::test_published_check_values[CRC-16/USB]` | — |
| Let a second machine change active CRC controls. | `test_crc.py::test_the_unit_belongs_to_the_machine_that_switched_it_on` | — |
| Pin 24 never reports a match. | `test_crc.py::test_crc_ok_decides_on_a_usb_data_packet_and_a_token` | — |
| Pin 25 always reads zero. | `test_crc.py::test_crc_send_appends_the_crc_to_what_the_program_sent` | — |
| Mask out control pin 26. | `test_crc.py::test_crc_ok_decides_on_a_usb_data_packet_and_a_token` | — |

[L146](../../docs/isa.md?plain=1#L146)

> Moving words from one machine to another — `EXTCTRL.TXLINK`: the TX FIFO is fed by the RX FIFO of the machine before

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Disconnect RX from the next TX. | `test_fifo_link.py::test_words_cross_in_order_and_nothing_is_lost_under_back_pressure` | — |

[L147](../../docs/isa.md?plain=1#L147)

> Reading X, Y, ISR, OSR — `SMx_DBG_*` registers

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Read zero for X. | `test_model_programs.py::test_fifo_join_gives_eight_deep_tx` | — |
| Read zero for Y. | `test_store_demo.py::test_other_contents_and_other_addresses[5]` | — |
| Read zero for ISR. | **no test fails** | `test_debug_reads_of_shift_registers` |
| Read zero for OSR. | **no test fails** | `test_debug_reads_of_shift_registers` |

[L148](../../docs/isa.md?plain=1#L148)

> `OUT_STICKY`, `INLINE_OUT_EN`, `OUT_EN_SEL` — not implemented (bits read 0)

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Make OUT_STICKY writable and readable. | **no test fails** | `test_unimplemented_execctrl_fields_read_zero` |
| Make INLINE_OUT_EN writable and readable. | **no test fails** | `test_unimplemented_execctrl_fields_read_zero` |
| Make OUT_EN_SEL writable and readable. | **no test fails** | `test_unimplemented_execctrl_fields_read_zero` |

[L149](../../docs/isa.md?plain=1#L149)

> `irq prev/next`, `mov rxfifo[]` (RP2350) — not implemented; execute as no-ops

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Increment X on MOV RXFIFO[], ISR. | **no test fails** | `test_no_op_takes_one_tick[32792]` |
| Increment X on MOV OSR, RXFIFO[]. | **no test fails** | `test_no_op_takes_one_tick[32920]` |

The IRQ forms on this line already have an effect. See the two single-word programs below.

[L150](../../docs/isa.md?plain=1#L150)

> Instruction written to `SMx_INSTR` — executes on the next clock, whether or not the machine is enabled and whatever the divider; its delay then counts in ticks as usual

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Discard the host request before the next clock. | `test_defined_behaviour.py::test_rule1_bits_already_shifted_in_are_kept_while_the_in_waits` | — |
| Hold each host request for one extra clock before dispatch. | `test_defined_behaviour.py::test_rule5_irq_set_wins_over_clear_in_the_same_cycle` | — |
| Require enable for host instructions. | `test_defined_behaviour.py::test_rule7_set_count_above_five_is_clamped` | — |
| Require a divider tick for host instructions. | `test_onewire_device.py::test_reset_presence_and_read_rom` | — |
| Discard delay on a host instruction. | **no test fails** | `test_host_instruction_keeps_delay_until_enabled_ticks` |
| Count down delay on intervening divider clocks. | `test_model_programs.py::test_uart_tx_waveform` | — |

[L152](../../docs/isa.md?plain=1#L152)

> Reserved encodings execute as no-ops and take one tick.

These changes use reserved forms that do execute as no-ops with a zero delay field. Other reserved forms are counterexamples below.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Increment X for PUSH/PULL with a nonzero index below 16. | **no test fails** | `test_no_op_takes_one_tick[32769]` |
| Increment X for IRQ with argument bit 7 set. | **no test fails** | `test_no_op_takes_one_tick[49280]` |
| Load delay 1 for reserved SET destinations. | **no test fails** | `test_no_op_takes_one_tick[57441]` |

## Defined behaviour

[L159–163](../../docs/isa.md?plain=1#L159-L163)

> **IN with autopush, RX FIFO full.** An IN that would complete a word for which there is no room takes nothing: the ISR and its count stay as they were, and the IN is run again on every tick until there is room. The word that is then pushed holds the source as it is at that moment, so pins that changed during the wait show their new level.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Keep the provisional ISR on a failed autopush. | `test_defined_behaviour.py::test_rule1_bits_already_shifted_in_are_kept_while_the_in_waits` | — |
| Keep the provisional count on a failed autopush. | **no test fails** | `test_autopush_preserves_the_partial_count_on_each_retry` |
| Skip the IN when autopush finds RX full. | `test_defined_behaviour.py::test_rule1_bits_already_shifted_in_are_kept_while_the_in_waits` | — |
| Insert an idle tick before retrying a blocked autopush. | **no test fails** | `test_autopush_preserves_the_partial_count_on_each_retry` |
| Latch the pins on the first blocked IN and reuse that sample on retry. | `test_defined_behaviour.py::test_rule1_in_autopush_with_rx_full_runs_again` | — |

[L168–169](../../docs/isa.md?plain=1#L168-L169)

> **OUT with autopull, OSR empty.** The OUT stalls for at least one tick while the refill happens, as in the datasheet's pseudocode.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Consume a ready TX word immediately on empty OUT, saving the stall. | `test_demos.py::test_the_picture_in_the_repository_is_the_one_a_run_draws[bridge]` | — |

[L170–174](../../docs/isa.md?plain=1#L170-L174)

> **PULL with autopull enabled** is a no-op while the OSR is full (nothing shifted out since it was loaded), so a `pull` after the automatic refill does not throw the fresh word away. This is the datasheet's "barrier", and it is why pico-sdk drains a FIFO with `out null, 32` instead of `pull` when autopull is on. A partly used OSR is replaced, as without autopull.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Remove the fresh-word barrier. | `test_defined_behaviour.py::test_rule3_pull_is_a_barrier_after_background_refill` | — |
| Write OUT NULL data into X. | `test_spi_target.py::test_bytes_both_ways` | — |
| Ignore PULL on a partly shifted OSR with autopull off. | `test_model_programs.py::test_uart_tx_waveform` | — |
| Ignore PULL on a partly shifted OSR with autopull on. | `test_defined_behaviour.py::test_rule3_pull_replaces_a_partly_used_osr` | — |

[L175–177](../../docs/isa.md?plain=1#L175-L177)

> **Non-blocking PUSH to a full FIFO** drops the data, clears the ISR and sets `FDEBUG.RXSTALL`. **Non-blocking PULL from an empty FIFO** copies X to the OSR.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Overwrite oldest RX entry on overflow. | `test_defined_behaviour.py::test_rule4_nonblocking_push_to_full_fifo_drops_and_flags` | — |
| Leave the ISR and count intact when a nonblocking PUSH overflows. | **no test fails** | `test_nonblocking_overflow_clears_nonzero_data` |
| Suppress RXSTALL for nonblocking overflow. | `test_defined_behaviour.py::test_rule4_nonblocking_push_to_full_fifo_drops_and_flags` | — |
| Substitute zero for X. | `test_defined_behaviour.py::test_rule4_nonblocking_pull_from_empty_fifo_copies_x` | — |

[L178–179](../../docs/isa.md?plain=1#L178-L179)

> **IRQ flags:** a set and a clear of the same flag in the same cycle leave it set.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Let clear beat set. | `test_defined_behaviour.py::test_rule5_irq_set_wins_over_clear_in_the_same_cycle` | — |

[L180–183](../../docs/isa.md?plain=1#L180-L183)

> **Delay** applies after the instruction completes, including after a stall, and whether or not a JMP is taken. It is ignored on `out exec` / `mov exec` (the executed instruction's own delay applies). An instruction written by the host keeps its delay: the official Manchester receiver relies on it.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Drop delay on successful WAIT. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| Lose the delay only on a WAIT that had stalled. | `test_defined_behaviour.py::test_rule6_delay_runs_after_a_stalled_instruction_completes` | — |
| Ignore delay on taken JMP. | `test_model_programs.py::test_uart_tx_waveform` | — |
| Ignore delay on untaken JMP. | `test_model_programs.py::test_uart_tx_waveform` | — |
| Apply the outer OUT EXEC delay. | **no test fails** | `test_exec_uses_only_the_inner_delay[out exec, 16]` |
| Apply the outer MOV EXEC delay. | **no test fails** | `test_exec_uses_only_the_inner_delay[mov exec, x]` |
| Discard the injected non-host word’s own delay. | `test_i2c.py::test_in_standard_mode_every_time_the_standard_names_is_met` | — |
| Discard delay on a host instruction. | **no test fails** | `test_host_instruction_keeps_delay_until_enabled_ticks` |

[L184–185](../../docs/isa.md?plain=1#L184-L185)

> **Counts above the limits** (`OUT_COUNT` > 32, `SET_COUNT` or `SIDESET_COUNT` > 5) are clamped.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Clamp excess OUT_COUNT to 31. | **no test fails** | `test_out_count_clamps_to_32[33]` |
| Clamp excess SET_COUNT to four. | `test_defined_behaviour.py::test_rule7_set_count_above_five_is_clamped` | — |
| Clamp excess SIDESET_COUNT to four. | **no test fails** | `test_five_side_set_bits_and_no_delay[6]` |

[L186](../../docs/isa.md?plain=1#L186)

> **Both FIFO join bits set:** both FIFOs have depth zero.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Give TX one slot on double join. | **no test fails** | `test_double_join_has_no_room_in_either_fifo` |
| Give RX one slot on double join. | **no test fails** | `test_double_join_has_no_room_in_either_fifo` |

[L187–188](../../docs/isa.md?plain=1#L187-L188)

> **Watchdog timing:** the vector is taken on the tick after 2^N consecutive stalled ticks, if the instruction would stall again on that tick.

| Change in the scratch copy | First existing failure | First new failure if missed |
| --- | --- | --- |
| Vector on stall number 2^N. | `test_onewire_device.py::test_how_long_a_low_is_a_reset` | — |
| Vector even when the wait succeeds at the deadline. | `test_onewire_device.py::test_how_long_a_low_is_a_reset` | — |
| Retain the watchdog count across successful ticks. | `test_dali_rx.py::test_commands_arrive` | — |

## Counterexamples

These are minimal instruction sequences on the **unchanged** model. Each independent row starts with a fresh `Mimic()`, SM0 enabled at PC 0 and reset state unless specified. Put the word in slot 0 and call `step()` once. Raw words bypass the assembler, which refuses cross-block IRQ syntax. The external assembler emitted the four cross-block words below with `.pio_version 1`. The model ignores bit 3 of the IRQ index, so PREV behaves like a local index and NEXT like a local relative index.

| Claim | Shortest program | Observed result |
| --- | --- | --- |
| [L149](../../docs/isa.md?plain=1#L149) · IRQ PREV is a no-op | `.word 0xc008` (`irq prev 0`) | IRQ changes from 0 to 1. |
| L149 · IRQ NEXT is a no-op | `.word 0xc018` (`irq next 0`) | IRQ changes from 0 to 1. On SM0 the local relative index also resolves to flag 0. |
| L149 · The corresponding WAIT encodings, if included | `.word 0x20c8` or `.word 0x20d8` (`wait 1 irq prev 0` or `next 0`) | Each stalls at PC 0 on the local flag. |
| [L152](../../docs/isa.md?plain=1#L152) · Reserved IN source 4 | `.word 0x4081` | The ISR count goes from 0 to 1. |
| L152 · Reserved MOV source 4 | `.word 0xa02c` | MOV inverts a zero source and writes 0xffffffff to X. |
| L152 · Reserved MOV operation 3 | `.word 0xa0fb` | MOV copies NULL into OSR and resets its count from 32 to 0. |

For example, from `sw` the following runs the first counterexample. Replace the word to inspect the others.

```python
from mimic.model import Mimic

m = Mimic()
m.imem[0][0] = 0xc008
m.sm_enable = 1
m.step()
s = m.sm[0]
print(s.pc, m.irq, s.x, s.isr_cnt, s.osr_cnt)  # 1 1 0 0 32
```

## Encoding verdicts

**Keep the local IRQ decoding and correct the page.** The RP2040 rule accounts for the observed flags. **Change the model and chip together for the three reserved fields** to honour Mimic's own no-op promise. Neither datasheet specifies the result of those reserved instructions. This PR leaves both implementations unchanged.

| Instruction | [ISA page](../../docs/isa.md#differences-from-the-rp2040) | Python model | Verilog | RP2040 PIO rule | RP2350 PIO rule | Recommendation |
| --- | --- | --- | --- | --- | --- | --- |
| `0xc008` IRQ PREV 0 | L149 says no-op | Sets local flag 0 on SM0 and SM1 | Sets local flag 0 on both | Set local flag 0 by the index rule | Set flag 0 in previous block | Correct page. Document local absolute alias. |
| `0xc018` IRQ NEXT 0 | L149 says no-op | Sets local flag 0 on SM0, 1 on SM1 | Sets local flag 0 on SM0, 1 on SM1 | Set local flag 0 relative to SM | Set flag 0 in next block | Correct page. Document local relative alias. |
| `0x20c8` WAIT 1 IRQ PREV 0 | L47 says wait and clear. L149 does not name WAIT. | Stalls, then clears local flag 0 on either SM | Same stall and clear of flag 0 | Wait on local flag 0 and clear it | Wait on previous block's flag 0 and clear it | Clarify page. Keep local absolute wait. |
| `0x20d8` WAIT 1 IRQ NEXT 0 | Same WAIT rule, no explicit NEXT case | Stalls, then clears local flag 0 on SM0, 1 on SM1 | Same stall and clear of flag 0 or 1 | Wait on local relative flag and clear it | Wait on next block's flag 0 and clear it | Clarify page. Keep local relative wait. |
| `0x4081` IN source `100`, 1 | L152 says one-tick no-op | Shifts in zero, ISR count 0 → 1 | Shifts in zero, count 0 → 1 | Source reserved, result unspecified | Source reserved, result unspecified | Change model and chip. Skip shift and count update. |
| `0xa02c` MOV X, inverted source `100` | L152 says one-tick no-op | Inverts zero, X becomes `0xffffffff` | X becomes `0xffffffff` | Source reserved, result unspecified | Source reserved, result unspecified | Change model and chip. Suppress destination write. |
| `0xa0fb` MOV OSR, operation `11`, NULL | L152 says one-tick no-op | Copies zero, OSR count 32 → 0 | OSR zero, count 32 → 0 | Operation reserved, result unspecified | Operation reserved, result unspecified | Change model and chip. Preserve OSR and count. |

### How the manuals decide the cases

- [RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf), build `3184e62-clean`, §§3.4.9.1–2 (pp. 329–330) and 3.4.3.2 (pp. 323–324). The five-bit index selects a local flag with bits 2–0. Bit 4 adds the SM number to bits 1–0 modulo four. WAIT uses the same rule. Bit 3 has no stated role. The local results above follow from applying that rule to raw words. The manual defines no PREV or NEXT mnemonic and gives no separate guarantee for words with bit 3 set.
- [RP2350 datasheet](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf), build `c0acc5b-clean`, §§11.4.11.1–2 (p. 886) and 11.4.3.2 (pp. 877–878). Bits 4–3 select local (`00`), previous (`01`), relative (`10`) or next (`11`). Previous and next wrap around the PIO blocks. Mimic has no neighbour. Its raw words still have local effects, so software must avoid them when it needs cross-block signalling.
- RP2040 §§3.4.4.2 and 3.4.8.2 (pp. 324–325, 328–329) and RP2350 §§11.4.4.2 and 11.4.10.2 (pp. 878–879, 884–885) label all three disputed fields reserved. Neither manual chooses between a no-op and the observed effects. Both [the page](../../docs/isa.md?plain=1#L152) and [the encoding module](../mimic/isa.py#L3-L6) promise no-ops for Mimic's reserved words. That local contract is the reason to keep the page's rule. The IN case here is source 4. Mimic explicitly lists source 5 as STATUS.

The [Python index calculation](../mimic/isa.py#L96-L104) and [Verilog index wires](../../src/mimic_sm.v#L336-L338) both omit bit 3. The Python [IN](../mimic/model.py#L721-L724) and [MOV](../mimic/model.py#L874-L880) source lists and the [shared Verilog selector](../../src/mimic_sm.v#L229-L245) supply zero for source 4. Operation 3 passes the MOV source through unchanged.

### Clock-by-clock check

Run `make -C verif/lockstep COCOTB_TEST_MODULES=test_isa_encodings` from the repository root. The [two tests](../../verif/lockstep/test_isa_encodings.py) passed with Icarus and cocotb using both default storage and `STORAGE=latch` with the cell library. The harness compares the Python and Verilog snapshots on each stepped clock, including setup, stalls and flag writes. The assertions record current behaviour and should change with any deliberate fix.

Each word starts at PC 0. IRQ and the reserved instructions advance to PC 1 in one tick. WAIT holds PC 0 until the host sets the selected flag, then clears it and advances on the following clock. Two extra probes distinguish data changes from counter changes. With ISR initially all ones, `0x4081` leaves `0x7fffffff`. With X set to 21, operation 3 in `0xa0f9` copies 21 to OSR.

## Where the short descriptions need context

These literal readings have exceptions. Several are explained elsewhere in the same document or in [the register descriptions](../../docs/registers.md).

| Lines | Minimal example and initial conditions | Observation |
| --- | --- | --- |
| 5–7, 60–69 | `wait 1 gpio 0` with the pin low | PC remains 0. One tick covers an evaluation. A stalled instruction can take many ticks. Background autopull can also change OSR on an idle tick, as the delay test shows. |
| 46, 144 | `out pins, 1` then `jmp x-- 0`, with CODER on, stuffing after one 1, OUT base 8, count 2, X = 0, OSR loaded with 1, shift right | With a stuff bit due, the jump is taken and X stays 0. This is the uncounted loop turn. |
| 48, 152 | `.word 0x40a8` (`in status, 8`) | The model shifts eight bits and the assembler accepts STATUS. The disassembler labels source 5 reserved. The ISA table agrees with execution here. |
| 65–67, 150 | Write `0xe021` (`set x, 1`) to SM0_INSTR while disabled and step once | X becomes 1 and PC stays 0. A non-jumping injected instruction does not advance the memory PC. |
| 130–131 | `out x, 12` with right shift, autopull at 10 and just 0xabcd in TX. Step twice to include the initial refill. | X is 0xbcd and the OSR count is **12**. The count saturates at 32. The threshold decides emptiness. The sentence about stopping at the threshold attributes that behaviour to the Pico. |
| 140 | No instruction needed. Enable PAIR_EN and Manchester mode, select pair 0, bypass input sync and present 1 on pad 0 while the receiver is idle. | Pin 27 reads 0. In Manchester mode it reports reception of a frame. |
| 143 | `set pindirs, 1` at base 0 with EDGESYNC, divider 8, IN base 0 and sync bypass. Step with pad 0 low and then high. | The second clock decrements the divider from 7 to 6. An edge on a driven pad does not restart it at 3. |
| 47, 152 | `.word 0x20e4` with JMP pin 0 low | The offset field is 4, outside the listed range 0–3. The model uses only the low two bits and stalls on pin 0. This matters if the upper bits are considered reserved. |
| 152 | `.word 0x8101` with side-set off | The reserved PUSH form advances PC but loads delay 1. The one-tick wording excludes the delay field. |
| 187–188 | `pull block` with empty TX, watchdog enabled, N = 0, vector 9. Step twice. | PC stays 0 with watchdog count 0. WAIT, IRQ WAIT and the coded IN waiting for a Manchester bit are the watchdog cases. A FIFO stall does not qualify. |

## Limits

The baseline covered 1,588 collected cases across four groups. Of these, 1,584 passed, two failed and two skipped. Two failures reproduced on unmodified code. `test_check.py::test_the_list_and_a_wrong_name` could not find `sudo`. `test_board.py::test_wire_test_under_micropython` overrides PATH with `/usr/bin:/bin`, which excludes the installed interpreter. Two tests skipped in the scratch archive. The history check passed when rerun in the Git checkout. The compiled replay simulation was unavailable.

For lines 124–126 the counted change targets an OUT going **past** a short threshold. I separately tried deferring refill even when the count exactly met a short threshold. No test failed in a focused sample of 104 existing cases. The new `test_refill_on_the_tick_that_crosses_a_short_threshold` failed on this broader change too. That exploratory run is outside the totals.

The mutation tests exercise the Python implementation. The directed lockstep check covers the words in the verdict table and the two extra probes. Neither check establishes physical silicon behaviour, every possible input, arbitrary clock drift, all reserved words or the behaviour of an external SDK. The introduction, navigation, provenance, historical measurements and driver advice are outside the executable claims. The keyword and example comparisons use the supplied tools, without a new Pico measurement.
