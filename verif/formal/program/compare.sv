// SPDX-License-Identifier: Apache-2.0
// Expose the latch, divider, coder half-bit and stall observation missing
// from the debug port. The reference steps compute all predictions.
module compare(input clk);
    reg valid = 0;
    always @(posedge clk) valid <= 1;
`ifdef INDUCT
    (* anyconst *) wire start_running;
    wire run = valid || start_running;
`else
    reg run = 0;
    always @(posedge clk) run <= 1;
`endif
`ifndef MACHINE
`define MACHINE 2'd0
`endif
`ifdef FIRST
    (* anyseq *) wire [15:0] fetched;
    // One ordinary program starting from power-on settings and empty FIFOs.
    wire [31:0] clkdiv = 32'h10000, execctrl = 32'h1f000,
                shiftctrl = 32'hc0000, pinctrl = 32'h14000000;
    wire enabled = run, inject = 0, restart = 0, restart_div = 0;
    wire [15:0] injected = 0;
    wire [31:0] pins = 0, tx_word = 0;
    wire [3:0] tx_level = 0, rx_level = 0;
    wire [7:0] irq = 0;
`else
    (* anyseq *) wire [15:0] fetched;
    (* anyseq *) wire [31:0] clkdiv, execctrl, shiftctrl, pinctrl, pins, tx_word;
    (* anyseq *) wire enabled, inject, restart, restart_div;
    (* anyseq *) wire [15:0] injected;
    (* anyseq *) wire [3:0] tx_level, rx_level;
    (* anyseq *) wire [7:0] irq;
    always @* begin
        // CTRL and SM_INSTR are different addresses on the one write bus.
        assume (!(inject && (restart || restart_div)));
        assume (clkdiv[31:16] != 0 || clkdiv[15:8] == 0);
        assume (execctrl[23:17] == 0);
        assume (pinctrl[31:29] <= 5 && pinctrl[28:26] <= 5 && pinctrl[25:20] <= 32);
        assume (tx_level <= (shiftctrl[31] ? 0 : shiftctrl[30] ? 8 : 4));
        assume (rx_level <= (shiftctrl[30] ? 0 : shiftctrl[31] ? 8 : 4));
    end
`endif

    wire [31:0] x, y, isr, osr, state, rx_data, pins_val, pins_mask, dirs_val, dirs_mask;
    wire [4:0] pc;
    wire [15:0] div_cnt, exec_instr, cur_instr;
    wire [7:0] div_frac, irq_set, irq_clr;
    wire tx_pop, rx_push, txstall, rxstall, dut_stall;
    wire crc_step, crc_sent, mrx_take, wdt_fire;
    wire [4:0] page_mask;
    wire [2:0] crc_pins_mask;
    wire flip, exec_stalled, active, evaluate;
`ifdef MEASURED
    localparam [7:0] PIO_COMPAT = 8'h40;
    // Independent physical samples. Virtual inputs 16..31 have one age.
    (* anyseq *) wire [15:0] pads_now;
    wire div_late, new_div_late;
    wire [15:0] selected, readback;
    wire [2:0] wait_flag, new_wait_flag;
    wire blocked, new_blocked, poll, dut_poll, exec_status, indexed_unmeasured;
`else
    localparam [7:0] PIO_COMPAT = 8'h00;
    wire [15:0] pads_now = pins[15:0];
`endif
    mimic_sm dut (
`ifdef MEASURED
        .wait_index(wait_flag), .child_blocked(blocked), .poll_irq(dut_poll),
        .instr(selected), .div_late(div_late),
`endif
        .pio_options({PIO_COMPAT[7:6], PIO_COMPAT[2:1]}), .pads_now(pads_now),
        .cod_tx_flip(flip), .exec_stalled(exec_stalled), .active(active), .evaluate(evaluate),
        .clk(clk), .rst_n(run), .en(enabled), .restart(restart), .clkdiv_restart(restart_div),
        .cfg_clkdiv(clkdiv), .cfg_execctrl(execctrl), .cfg_shiftctrl(shiftctrl),
        .cfg_pinctrl(pinctrl), .cfg_extctrl(32'b0), .cfg_wdt_limit(24'b0),
        .force_valid(inject), .force_instr(injected), .mem_instr(fetched),
        .pins(pins), .irq(irq), .tx_level(tx_level), .rx_level(rx_level), .tx_data(tx_word),
        .tx_empty(tx_level == 0), .rx_full(shiftctrl[30] || rx_level == (shiftctrl[31] ? 8 : 4)),
        .pad_oe(8'b0), .cod_nrzi(1'b0), .cod_stuff(3'b0), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .pc_o(pc), .dbg_x(x), .dbg_y(y), .dbg_isr(isr), .dbg_osr(osr), .dbg_state(state),
        .stall(dut_stall), .div_cnt(div_cnt), .div_frac(div_frac), .exec_instr(exec_instr),
        .cur_instr(cur_instr), .tx_pop(tx_pop), .rx_push(rx_push), .rx_data(rx_data),
        .txstall(txstall), .rxstall(rxstall), .pins_val(pins_val), .pins_mask(pins_mask),
        .dirs_val(dirs_val), .dirs_mask(dirs_mask), .irq_set(irq_set), .irq_clr(irq_clr),
        .crc_step(crc_step), .crc_sent(crc_sent), .mrx_take(mrx_take), .wdt_fire(wdt_fire),
        .page_mask(page_mask), .crc_pins_mask(crc_pins_mask)
    );

    wire [5:0] ni = state[5:0], no = state[13:8];
    wire [4:0] delay = state[20:16];
    wire pending = state[25], waiting = state[26], forced = state[27];
    wire [31:0] new_x, new_y, new_isr, new_osr, levels, directions, level_mask, dir_mask, pushed;
    wire [5:0] new_ni, new_no;
    wire [4:0] new_pc, new_delay;
    wire [15:0] new_latch, new_remaining, instruction;
    wire [7:0] new_fraction, raise_irq, clear_irq, new_irq;
    wire new_waiting, new_pending, new_forced, push, pop, stall, rx_stall, tx_stall, tick, issue;
`ifdef MEASURED
    measured_step spec (
        .pads_now({pins[31:16], pads_now}),
`else
    pio_step spec (
`endif
        .id(`MACHINE), .latch(exec_instr), .remaining(div_cnt), .fraction(div_frac),
        .other_sets(8'b0), .other_clears(8'b0), .*
    );

    wire [2:0] opcode = instruction[15:13];

`ifndef MEASURED
    // IRQ-WAIT-SIDE. Independently locate the extra writes, one data
    // bit at a time. The invariant identifies waiting as IRQ WAIT only.
    // Index 12 is the enable instead of data when SIDE_EN is set.
    wire [2:0] width = pinctrl[31:29];
    wire retry = issue && waiting && (!execctrl[30] || instruction[12]);
    reg [31:0] extra, repeated;
    integer k;
    always @* begin
        extra = 0;
        repeated = 0;
        for (k=0; k<5; k=k+1)
            if (retry && k + execctrl[30] < width) begin
                extra[(pinctrl[14:10] + k) % 32] = 1;
                repeated[(pinctrl[14:10] + k) % 32] = instruction[13 - width + k];
            end
    end
    wire [31:0] extra_levels = execctrl[29] ? 0 : extra;
    wire [31:0] extra_dirs = execctrl[29] ? extra : 0;
`endif

    // Use the common next-clock host slot on a stopped machine.
    // MEASURED also permits interrupted delays and arbitrary timing bits.
    always @* if (run) begin
        assume (!restart);
`ifdef MEASURED
        if (inject) assume (!enabled && !pending && !waiting);
        // INDEXED-FIFO: exclude only the unmeasured variants when issued,
        // whether fetched, forced or produced by MOV/OUT EXEC.
        // In induction the successor need not issue an allowed word:
        // check its state even if that word would end the comparison.
`ifdef INDUCT
        if (!valid && issue) assume (!indexed_unmeasured);
`else
        if (issue) assume (!indexed_unmeasured);
`endif
`else
        if (inject) assume (!enabled && !pending && !waiting && delay == 0 &&
                            injected[12:8] == 0);
`endif
    end
`ifdef COVERS
    // Require completion. In particular, use actual successful transfers
    // for both FIFO opcodes. This task asks for witnesses only.
    always @* if (run && issue && !pending && !stall && !dut_stall) begin
        cover (opcode == 0);
        cover (opcode == 1 && instruction[6:5] != 3);
        cover (opcode == 2 && instruction[7:5] == 0);
        cover (opcode == 3);
        cover (opcode == 4 && instruction[7:0] == 8'h20 && rx_push);
        cover (opcode == 4 && instruction[7:0] == 8'ha0 && tx_pop);
        cover (opcode == 5 && instruction[7:0] == 8'h21);
        cover (opcode == 6 && instruction[7:0] == 0 && irq_set[0]);
        cover (opcode == 7 && instruction[7:5] == 1);
    end
`elsif FDEBUG
    // Only the two machine-generated FDEBUG events. A waiting instruction
    // and an instruction which raises a debug event are distinct questions.
    always @* if (run) begin
        assert (txstall == tx_stall);
        assert (rxstall == rx_stall);
    end
`else
    // The host must not patch the word under an unchanged PC.
    reg [15:0] old_word;
    reg [4:0] old_pc;
    reg was_running;
    always @(posedge clk) begin
        old_word <= fetched;
        old_pc <= pc;
        was_running <= run;
    end
`ifdef MEASURED_COVERS
    // Follow a fetched IRQ WAIT through a high poll, release and delay.
    // At first issue IRQ has no main pin write, so a nonzero mask must
    // be side-set. No assumptions about which program reaches it.
    wire first_irq = run && issue && !pending && opcode == 6 &&
                     instruction[7:5] == 1 && |irq_set;
    wire high_poll = run && waiting && dut_poll && irq[wait_flag] &&
                     !evaluate && !pins_mask && !dirs_mask;
    reg wrote_level, wrote_dir, delayed, held, released, forced_delay;
    // Follow the probe's IRQ WAIT 4 and SET on pin 6 at divider 3.
    // Both gap clocks are visible. Only the second sees the flag low.
    wire div3 = run && clkdiv == 32'h00030000 && !restart_div;
    reg started = 0, flag_high = 0, gap_clear = 0, stopped_clear = 0;
    wire idle_clear = flag_high && div3 && waiting && !irq[4] && !tick;
    wire next_set = div3 && !waiting && !pending && issue && !stall &&
                    instruction == 16'he001 && pins_mask[6] && pins_val[6];
    always @(posedge clk) begin
        started <= div3 && first_irq && instruction == 16'hc024;
        flag_high <= started && div3 && waiting && irq[4] && !tick && enabled;
        gap_clear <= idle_clear && enabled;
        stopped_clear <= idle_clear && !enabled;
        wrote_level <= first_irq && |pins_mask;
        wrote_dir <= first_irq && |dirs_mask;
        delayed <= first_irq && new_delay != 0;
        held <= high_poll && delayed && delay != 0 && (wrote_level || wrote_dir);
        released <= run && held && dut_poll && !irq[wait_flag] && delay != 0;
        forced_delay <= run && forced && issue && !stall && delay != 0 &&
                        !enabled && cur_instr != selected && instruction[12:8] != 0;
    end
    // Each parent queues SET X, 1 with one tick to spend. Require
    // the same live word during countdown and at the child's issue.
    wire parent = run && issue && !pending && !stall && new_pending &&
                  new_delay == 1 && new_latch == 16'he021;
    wire child = run && pending && !forced && !blocked && instruction == 16'he021;
    wire countdown = child && tick && !issue && delay == 1;
    wire executed = child && issue && !stall && delay == 0 && new_x == 1;
    reg [1:0] queued = 0, spent = 0;
    // At 1.5, see three pulses, a gap and a pulse. Start at reset.
    wire half = run && enabled && !restart_div && clkdiv == 32'h00018000;
    reg [3:0] pulses = 0;
    always @(posedge clk) begin
        queued <= {parent && opcode == 5, parent && opcode == 3};
        spent <= countdown ? queued : 2'b0;
        pulses[0] <= half && !was_running && tick;
        pulses[1] <= half && pulses[0] && tick && !div_late && new_div_late;
        pulses[2] <= half && pulses[1] && tick && div_late && new_remaining == 1;
        pulses[3] <= half && pulses[2] && !tick && div_cnt == 1;
    end
    // Like the input-age probe, test pad 6 on a rising transition.
    wire rising = issue && !pending && pads_now[6] && !pins[6] &&
                  execctrl[28:24] == 6 && pinctrl[19:15] == 6;
    always @* if (valid && run) begin
        cover (high_poll && wrote_level);
        cover (high_poll && wrote_dir);
        cover (high_poll && delayed && delay != 0);
        cover (released && tick && !issue && !waiting && delay != 0 && new_delay < delay);
        cover (forced_delay && !pending && tick && !issue && !waiting && new_delay < delay);
        cover (blocked && !forced && exec_stalled && cur_instr != selected);
        cover (gap_clear && next_set);
        cover (stopped_clear && next_set);
        cover (spent[1] && executed);
        cover (spent[0] && executed);
        cover (pulses[3] && half && tick);
        cover (rising && instruction == 16'h00c2 && pc == 0 &&
               execctrl[16:12] == 31 && new_pc == 2);
        cover (rising && instruction == 16'h2086 && !stall);
        cover (rising && instruction == 16'h20a0 && stall);
        cover (rising && instruction == 16'h4001 && !shiftctrl[18] &&
               !shiftctrl[16] && !new_isr[0]);
        cover (rising && instruction == 16'ha020 && !new_x[0]);
    end
`endif
    wire invariant = !flip && ni <= 32 && no <= 32 &&
`ifdef MEASURED
        (!forced || pending) && (!blocked || pending) &&
        // A queued program child can still owe its parent's delay.
        // Only a child that has already tried and blocked has spent it.
        (!blocked || forced || delay == 0) && (!waiting || !pending);
`else
        (!forced || (pending && exec_instr[12:8] == 0)) && (!pending || delay == 0) &&
        (!waiting || (delay == 0 && opcode == 6 && instruction[7:5] == 1));
`endif
    always @* begin
        if (valid && was_running && pc == old_pc) assume (old_word == fetched);
`ifdef INDUCT
        if (!valid && run) assume (invariant);
`endif
        if (valid) assert (invariant);
    end
    always @* if (run
`ifdef INDUCT
        && !valid
`endif
    ) begin
`ifdef MEASURED
        assert ({active,evaluate,exec_stalled} == {tick,issue,exec_status});
        assert (dut_poll == poll);
        assert (cur_instr == readback);
        assert (selected == instruction);
`else
        assert ({active,evaluate,exec_stalled} == {tick,issue,forced});
        assert (cur_instr == instruction);
`endif
        assert (dut_stall == stall);
        assert (txstall == tx_stall);
        assert (rxstall == rx_stall);
        assert ({tx_pop,rx_push} == {pop,push});
        if (push) assert (rx_data == pushed);
        assert ({irq_set,irq_clr} == {raise_irq,clear_irq});
        // Exact difference, no unconstrained bits on either write plane.
        if (waiting) assert ({level_mask,dir_mask} == 0);
`ifdef MEASURED
        assert (pins_mask == level_mask);
        assert (dirs_mask == dir_mask);
`else
        assert (pins_mask == (level_mask | extra_levels));
        assert (dirs_mask == (dir_mask | extra_dirs));
        assert (((pins_val & extra_levels) | (dirs_val & extra_dirs)) == repeated);
`endif
        assert ((pins_val & level_mask) == (levels & level_mask));
        assert ((dirs_val & dir_mask) == (directions & dir_mask));
        assert ({crc_step,crc_sent,mrx_take,wdt_fire,page_mask,crc_pins_mask} == 0);
    end
`ifdef MEASURED
    // Check the history bits themselves on every edge, including idle
    // clocks. The induction hypothesis above also has a reset base and
    // a preservation assertion, like the counter bounds.
    reg [4:0] history;
    always @(posedge clk) history <= {new_div_late,new_blocked,new_wait_flag};
    always @* if (valid)
        assert ({div_late,blocked,wait_flag} == (was_running ? history : 5'b0));
`endif
    reg [192:0] prediction;
    always @(posedge clk)
        prediction <= {new_x,new_y,new_isr,new_osr,new_ni,new_no,new_pc,new_delay,
                       new_pending,new_forced,new_waiting,new_latch,new_remaining,new_fraction};
    always @* if (valid) begin
        if (!was_running) begin
            assert ({pc,x,y,isr,osr,ni,delay,waiting,pending,forced,div_cnt,div_frac} == 0);
            assert (no == 32);
        end else begin
            assert ({x,y,isr,osr,ni,no,pc,delay,pending,forced,waiting} == prediction[192:40]);
            if (pending) assert (exec_instr == prediction[39:24]);
            assert ({div_cnt,div_frac} == prediction[23:0]);
        end
    end
`endif
endmodule
