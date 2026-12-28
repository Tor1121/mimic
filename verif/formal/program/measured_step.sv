// SPDX-License-Identifier: Apache-2.0
// PIO_COMPAT = 0x40. Reuse the written pio_step (reference.sv) for
// unchanged rules, including its local word conventions and host slot.
// Sources below: RP2040 datasheet 576cee3-clean and experiments/design3
// at 881dd3ad9399d93e8ec04030a3b3f2be54c75a4b. D3, D3E, D3T and D3X
// refer to pico/measured/2026-12-22/raw.txt, D3Y to the adjacent
// pico-2026-12-22-d3y.txt. See interruption/README.md for ambiguities.
// A-D below refer to verif/silicon/pio_irq_release-2026-12-25.txt and
// pio_irq_release.py at ade5675e4563482ad4ec5eeb72da3027f0c44895.
// All inputs are pre-edge state or environment, never implementation decode.
// Non-default parameters are for negative controls only. They change
// one prediction without changing the environment or any assertion.
module measured_step #(
    parameter SPEND_EXEC = 1,
    parameter LATE_CARRY = 1,
    parameter SPLIT_INPUTS = 1,
    parameter DEFER_PAST = 1,
    parameter DEFER_EQUAL = 0
) (
    input [1:0] id,
    input [31:0] clkdiv, execctrl, shiftctrl, pinctrl,
    input enabled, restart, restart_div, inject,
    input [15:0] injected, fetched,
    input [31:0] pins, pads_now, tx_word,
    input [3:0] tx_level, rx_level,
    input [7:0] irq, other_sets, other_clears,
    input [31:0] x, y, isr, osr,
    input [5:0] ni, no,
    input [4:0] pc, delay,
    input waiting, pending, forced, blocked,
    input [2:0] wait_flag,
    input [15:0] latch, remaining,
    input [7:0] fraction,
    input div_late,

    output [31:0] new_x, new_y, new_isr, new_osr,
    output [5:0] new_ni, new_no,
    output [4:0] new_pc, new_delay,
    output new_waiting, new_pending, new_forced, new_blocked,
    output [2:0] new_wait_flag,
    output [15:0] new_latch, new_remaining,
    output [7:0] new_fraction,
    output new_div_late,
    output [31:0] levels, directions, level_mask, dir_mask,
    output push, pop, stall, rx_stall, tx_stall,
    output [31:0] pushed,
    output [7:0] raise_irq, clear_irq, new_irq,
    output tick, issue, poll, exec_status, indexed_unmeasured,
    output [15:0] instruction, readback
);
    // 3.5.7, table 385 and D3X 002/005/008/030/044. Even a blocked
    // slot leaves the memory word at ADDR visible to the reader.
    assign instruction = pending ? latch : fetched;
    assign readback = fetched;

    // D3E 110-141 (pico/check_edges.py), D3 102-103: all 32 indices
    // gave the index-zero transfer for unconditional nonblocking words.
    // Apply 3.4.6-7 to that transfer, with the independent timing field
    // of 3.4.1. Other levels, timing and word sources are extrapolations.
    // Exclude indexed PUSH/PULL with BLOCK or IFFULL/IFEMPTY on issue.
    assign indexed_unmeasured = instruction[15:13] == 4 &&
                                instruction[4:0] != 0 && instruction[6:5] != 0;

    function automatic irq_wait(input [15:0] word);
        irq_wait = word[15:13] == 6 && word[7:5] == 1;
    endfunction
    function automatic [15:0] action(input [15:0] word);
        // D3X 021/023/025/027: IRQ WAIT retires like IRQ SET on
        // first issue. Keep normal wrap, delay and side-set (3.4.9,
        // 3.5.1-2). Waiting is a separate obligation below.
        if (irq_wait(word)) action = word & 16'hffdf;
        else if (word[15:13] == 4 && word[6:5] == 0) action = word & 16'hffe0;
        else action = word;
    endfunction

    // 3.4.9, D3E 073-104: resolve the flag at issue, including REL.
    // D3Y 009-012/021-024 and merge/irqwait/comparison.tsv: no later
    // side-set, including release. Ordinary WAIT still retries normally.
    wire start_wait = issue && irq_wait(instruction);
    wire [1:0] low = instruction[1:0] + (instruction[4] ? id : 2'd0);
    assign new_wait_flag = start_wait ? {instruction[2], low} : wait_flag;
    // A: clearing IRQ4 while stopped leaves delay + 1 pulses to PC 2.
    // D: with zero delay, clear marker 5 gives SET at 7 for divisors
    // 1 and 3. At divisor 3, marker 6 gives SET at 10. Model this by
    // sampling the saved flag on every system clock, even when stopped.
    // This is inferred from timing, not a reading of the internal bit.
    // First issue starts the wait regardless of the previous flag value.
    assign new_waiting = !restart && (start_wait || (waiting && irq[wait_flag]));

    // Only a tick that starts waiting is spent on the wait. A low
    // sample between ticks frees the next tick for delay or issue.
    // D tests divisors 1 and 3, delays 0, 1 and 7. Generalising to
    // other phases, flags and fractional dividers is a prediction.
    assign poll = tick && waiting && !forced;

    // C: with autopull, TX levels 0,1,0,0 around the write and two
    // isolated ticks show refill on the first waiting tick. Use the
    // ordinary non-issuing tick for refill (3.5.4.2), holding the delay.
    wire [4:0] ordinary_delay;
    wire word_stall;
    assign stall = poll || word_stall;
    // verif/silicon/machines.md (MOV), second.md (MOV and OUT),
    // machines-2026-12-26.txt and second-2026-12-26.txt. A successful
    // program EXEC queues its child immediately but first spends the
    // parent's delay. RP2040 3.4.1 gives the bits left after side-set.
    // A stalled OUT has no child yet. Retain the forced-slot rule below.
    wire exec_parent = (instruction[15:13] == 5 && instruction[7:5] == 4) ||
                       (instruction[15:13] == 3 && instruction[7:5] == 7);
    wire spend = SPEND_EXEC && issue && exec_parent && !forced && !word_stall;
    wire [4:0] parent_delay = instruction[12:8] & (5'h1f >> pinctrl[31:29]);
    assign new_delay = poll ? delay : spend ? parent_delay : ordinary_delay;

    // machines.md: 1.5 gives pulses at 0,1,2,4,5,7. second.md and
    // second-summary-2026-12-26.txt distinguish late carry from a
    // strict threshold. Save overflow for the NEXT pulse, including
    // equality at 256. Keep the free-running divider and restart of
    // 3.5.5. Changing the divisor mid-period is an extrapolation.
    // A saved carry is dropped by INT = 0: 16 bits cannot count 65,537,
    // and going round would tick on the next clock.
    wire [8:0] total = {1'b0, fraction} + clkdiv[15:8];
    wire carry = LATE_CARRY ? div_late : total[8];
    assign new_div_late = !restart_div && (remaining == 0 ? total[8] : div_late);
    assign new_remaining = restart_div ? 16'd0 :
                           remaining != 0 ? remaining - 16'd1 :
                           clkdiv[31:16] - 16'd1 + (carry && clkdiv[31:16] != 0);

    // pio_input_age.py and pio_input_age-2026-12-26.txt: GPIO6
    // rises at 5,6,11. JMP PIN sees it at +3, IN/MOV at +4.
    // WAIT GPIO's marker precedes WAIT PIN's by one clock. Use the
    // newer sample for absolute and jump-pin tests. WAIT JMPPIN
    // follows the jump pin by local convention (docs/isa.md), not
    // a Pico observation. Only the IN_BASE path uses the older sample.
    wire direct = instruction[15:13] == 0 ||
                  (instruction[15:13] == 1 && (instruction[6:5] == 0 ||
                                               instruction[6:5] == 3));
    wire [31:0] inputs_seen = SPLIT_INPUTS && direct ? pads_now : pins;

    // D3X 033/047: forced MOV/OUT EXEC children run while stopped.
    // Extend the same permission through nested EXEC (unmeasured).
    // 3.5.7 and D3X 057-062: the underlying step ignores a forced
    // delay. B: after 0,1,4,8 ticks of NOP [9], forcing NOP, NOP [5]
    // or three NOPs left exactly as many ticks as the control. Other
    // forced words and counts remain an extrapolation.
    assign new_forced = !restart && (inject || (forced && new_pending));

    // D3X 001-014, 019-021, 029-032, 043-046: distinguish a blocked
    // slot from an untried EXEC child and from a retired IRQ WAIT.
    // Retain the original next-clock host convention: a forced slot is
    // busy from loading through completion. D3T 00-15 measures relative
    // issue latency, not the status bit on every intermediate clock.
    assign exec_status = forced || blocked;
    assign new_blocked = !restart && !inject && (issue ? pending && word_stall : blocked);

    // verif/silicon/public/README.md, "The case that differs", and
    // pio_refill-2026-12-26.txt. Compare the SATURATED count with the
    // pull threshold. For example 7 + 32 ends at 32, exactly on a
    // threshold of 32. Both five-bit encodings use zero to mean 32.
    wire [5:0] threshold = shiftctrl[29:25] == 0 ? 6'd32 : {1'b0, shiftctrl[29:25]};
    wire [5:0] length = instruction[4:0] == 0 ? 6'd32 : {1'b0, instruction[4:0]};
    wire [6:0] shifted = {1'b0, no} + length;
    wire [5:0] after_out = shifted > 32 ? 6'd32 : shifted[5:0];
    wire shifting = issue && instruction[15:13] == 3 && shiftctrl[17] && no < threshold;
    wire defer = shifting && ((DEFER_PAST && after_out > threshold) ||
                              (DEFER_EQUAL && after_out == threshold));
    // A successful OUT reads the OSR. Its only use of TX availability
    // is the automatic refill. Withhold that transfer for this tick.
    // On the next tick the ordinary empty-OSR rules apply, including
    // a stall and refill if another OUT tries to shift.
    wire [3:0] available = defer ? 4'd0 : tx_level;

    // Only decode the translated action. Never rewrite a held word or
    // translate data destined for the slot (3.5.7, D3X 029-035/043-049).
    wire [15:0] ordinary_latch;
    assign new_latch = issue || inject ? ordinary_latch : latch;
    // RP2040 3.5.5, Clock Dividers: "The state machine is completely
    // idle on cycles where clock enable is low". Substitute a nonzero
    // delay only on a poll, never on an idle clock that must hold delay.
    pio_step ordinary (
        .pins(inputs_seen), .tx_level(available), .new_remaining(),
        .fetched(action(fetched)), .latch(action(latch)), .instruction(),
        .waiting(1'b0), .delay(poll ? 5'd1 : delay),
        .new_delay(ordinary_delay), .stall(word_stall), .new_latch(ordinary_latch),
        .new_forced(), .new_waiting(), .*
    );
endmodule
