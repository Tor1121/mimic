// SPDX-License-Identifier: Apache-2.0
// Additional contract adapted from verif/formal/program/compare.sv at
// 21c88f7e7f1ed4f8cab09aa5172944507686d4cf. Original test unchanged.
// Expose the latch, divider, coder half-bit and stall observation missing
// from the debug port. Decode and all next-state logic live in step_contract.
module induction(input clk);
    reg valid = 0;
    always @(posedge clk) valid <= 1;
`ifdef REACH
    wire run = valid;
`else
    (* anyconst *) wire start_running;
    wire run = valid || start_running;
`endif
`ifdef DIRECT
    (* anyseq *) wire direct;
`else
    wire direct = 1'b0;
`endif
    (* anyseq *) wire [15:0] immediate;
    (* anyseq *) wire combined_mov, no_delay;
    (* anyseq *) wire [15:0] fetched;
    (* anyseq *) wire [31:0] clkdiv, execctrl, shiftctrl, pinctrl, pins, tx_word;
    (* anyseq *) wire enabled, inject, restart, restart_div;
    (* anyseq *) wire [15:0] injected;
    (* anyseq *) wire [3:0] tx_level, rx_level;
    (* anyseq *) wire [7:0] irq;
    always @* begin
        // CTRL and SM_INSTR are different addresses on the one write bus.
        assume (!(inject && direct));
        assume (!((inject || direct) && (restart || restart_div)));
        assume (clkdiv[31:16] != 0 || clkdiv[15:8] == 0);
`ifdef LEGACY
        assume (!combined_mov && !no_delay && !direct && execctrl[23:17] == 0);
`endif
        assume (pinctrl[31:29] <= 5 && pinctrl[28:26] <= 5 && pinctrl[25:20] <= 32);
        assume (tx_level <= (shiftctrl[31] ? 0 : shiftctrl[30] ? 8 : 4));
        assume (rx_level <= (shiftctrl[30] ? 0 : shiftctrl[31] ? 8 : 4));
    end

    wire [31:0] x, y, isr, osr, state, rx_data, pins_val, pins_mask, dirs_val, dirs_mask;
    wire [4:0] pc;
    wire [15:0] div_cnt, exec_instr, cur_instr;
    wire [7:0] div_frac, irq_set, irq_clr;
    wire tx_pop, rx_push, txstall, rxstall, dut_stall;
    wire crc_step, crc_sent, mrx_take, wdt_fire;
    wire [4:0] page_mask;
    wire [2:0] crc_pins_mask;
    wire flip, exec_stalled, active, evaluate;
    wire [34:0] saved, next_saved;
    mimic_sm dut (
`ifdef DIRECT
        .pio_options({direct,no_delay,combined_mov}), .direct_instr(immediate),
`else
        .pio_options({no_delay,combined_mov}),
`endif
        .held_valid(saved[34]), .held_dir(saved[33]), .held_set(saved[32]), .held_data(saved[31:0]),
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
    step_contract spec (
        .id(`MACHINE), .latch(exec_instr), .remaining(div_cnt), .fraction(div_frac),
        .other_sets(8'b0), .other_clears(8'b0), .*
    );

    // The invariant describes the suspended program, independent
    // of whether an immediate word is selected on this clock.
    wire [15:0] suspended = pending ? exec_instr : fetched;
    // At an IRQ retry the program word must still be there. The host
    // may inject a replacement, but may not patch the running program.
    reg [15:0] old_word;
    reg [4:0] old_pc;
    reg was_running;
    always @(posedge clk) begin
        old_word <= fetched;
        old_pc <= pc;
        was_running <= run;
    end
    wire invariant = !flip && ni <= 32 && no <= 32 &&
        (!forced || pending) && (!pending || delay == 0) &&
        (!waiting || (delay == 0 && suspended[15:13] == 6 && suspended[7:5] == 1));
    always @* begin
        if (valid && was_running && pc == old_pc) assume (old_word == fetched);
`ifndef REACH
        if (!valid && run) assume (invariant);
`endif
        if (valid) assert (invariant);
    end
    always @* if (run
`ifndef REACH
        && !valid
`endif
    ) begin
        assert ({active,evaluate,exec_stalled} == {tick,issue,forced});
        assert (cur_instr == instruction);
        assert (dut_stall == stall);
        assert (txstall == tx_stall);
        assert (rxstall == rx_stall);
        assert ({tx_pop,rx_push} == {pop,push});
        if (push) assert (rx_data == pushed);
        assert ({irq_set,irq_clr} == {raise_irq,clear_irq});
        assert ({pins_mask,dirs_mask} == {level_mask,dir_mask});
        assert ((pins_val & level_mask) == (levels & level_mask));
        assert ((dirs_val & dir_mask) == (directions & dir_mask));
        assert ({crc_step,crc_sent,mrx_take,wdt_fire,page_mask,crc_pins_mask} == 0);
    end
    reg [34:0] saved_prediction;
    always @(posedge clk) saved_prediction <= next_saved;
    reg [192:0] prediction;
    always @(posedge clk)
        prediction <= {new_x,new_y,new_isr,new_osr,new_ni,new_no,new_pc,new_delay,
                       new_pending,new_forced,new_waiting,new_latch,new_remaining,new_fraction};
    always @* if (valid) begin
        if (!was_running) begin
            assert ({pc,x,y,isr,osr,ni,delay,waiting,pending,forced,div_cnt,div_frac} == 0);
            assert (no == 32);
            assert (!saved[34]);
        end else begin
            assert (saved[34] == saved_prediction[34]);
            if (saved[34]) assert (saved == saved_prediction);
            assert ({x,y,isr,osr,ni,no,pc,delay,pending,forced,waiting} == prediction[192:40]);
            if (pending) assert (exec_instr == prediction[39:24]);
            assert ({div_cnt,div_frac} == prediction[23:0]);
        end
    end
endmodule
