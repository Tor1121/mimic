// SPDX-License-Identifier: Apache-2.0
// Specification for one arbitrary rising edge. The datapath supplies stall,
// wait_stall, ALU result and the taken branch. Choose the clock owner, slot,
// delay, saved flag, watchdog and PC independently. A word which the host
// writes on this edge can take effect only on the following edge.
wire s_m = pio_options[2];
wire [15:0] s_word = exec_valid ? exec_instr : mem_instr;
wire s_tick = en && !div_cnt;
wire s_poll = s_m && phase && !forced && s_tick;
wire s_sub = !forced && s_tick && !s_poll && |delay;
wire s_run = forced || (s_tick && !s_sub && !s_poll);
wire s_ok = s_run && !stall;
wire s_mov = s_word[15:13] == 5 && s_word[7:5] == 4;
wire s_out = s_word[15:13] == 3 && s_word[7:5] == 7;
wire s_child = s_mov || s_out;
wire s_wait = s_word[15:13] == 6 && s_word[7:5] == 1;
wire [1:0] s_rel = s_word[1:0] + SM_ID;
wire [2:0] s_irq = {s_word[2],s_word[4] ? s_rel : s_word[1:0]};
wire [4:0] s_after = (pc == cfg_execctrl[16:12]) ? cfg_execctrl[11:7] : pc + 5'd1;
wire [4:0] s_post = s_word[12:8] & (5'b11111 >> cfg_pinctrl[31:29]);
wire s_due = cfg_extctrl[30] ? wdt_cnt >= cfg_wdt_limit :
    ((wdt_cnt >> (cfg_extctrl[28:24] < 24 ? cfg_extctrl[28:24] : 23)) & 1) != 0;
wire s_blocked = s_poll ? irq[wait_index] : (s_run && stall && wait_stall);
wire s_fire = s_blocked && cfg_extctrl[16] && s_due;
wire s_expire_delay = S_DISCARD && s_m && s_fire;

// The clock advance, the retirement of the current instruction and the
// host write are separate decisions. A timeout redirects the current PC
// even if a force arrives or restart is asserted.
wire [4:0] s_pc = s_fire ? cfg_extctrl[21:17] : !s_ok ? pc :
    jump ? jump_addr : exec_valid ? pc : s_after;
wire [4:0] s_d = (restart || s_expire_delay || (!s_m && force_valid)) ? 0 :
    s_sub ? delay - 5'd1 :
    (!s_ok || (s_m && forced)) ? delay :
    // With MEASURED the delay of an EXEC parent is spent before its child
    // (measured: verif/silicon/machines.md).
    ((s_child && !s_m) || (forced && pio_options[1])) ? 0 : s_post;
wire s_phase = (restart || s_fire || (!s_m && force_valid)) ? 0 :
    s_poll ? irq[wait_index] :
    // With MEASURED a cleared flag ends the wait on any clock, between
    // ticks and stopped too: verif/silicon/pio_irq_release-2026-12-25.txt.
    !s_run ? phase && (!s_m || irq[wait_index]) :
    s_m ? (s_wait || (phase && forced)) :
    ((s_word[15:13] == 6) && !s_word[7] && !s_word[6] &&
     (phase ? irq[s_irq] : s_word[5]));
wire [2:0] s_saved = (s_m && s_run && s_wait) ? s_irq : wait_index;
wire s_clear = restart || s_fire;
wire s_valid = force_valid || (!s_clear && (s_ok ? s_child : exec_valid));
wire s_forced = force_valid || (!s_clear && forced && (!s_ok || (s_m && s_child)));
wire [15:0] s_slot = force_valid ? force_instr : (s_ok && s_child) ? res[15:0] : exec_instr;
wire s_stalled = !(restart || force_valid) &&
    (s_run ? exec_valid && stall && !s_fire : child_blocked);
wire [23:0] s_count = (restart || force_valid || s_fire) ? 0 :
    // An IRQ WAIT that ends between two ticks takes its count with it. This
    // line kept the count until December 28, as the Verilog and the model did.
    !(s_run || s_poll) ? ((s_m && phase && !irq[wait_index]) ? 0 : wdt_cnt) : !s_blocked ? 0 :
    (&wdt_cnt) ? wdt_cnt : wdt_cnt + 24'd1;

wire [56:0] s_state = {pc, delay, phase, wait_index, exec_valid, forced,
                       exec_instr, child_blocked, wdt_cnt};
wire [56:0] s_predict = {s_pc, s_d, s_phase, s_saved, s_valid, s_forced,
                         s_slot, s_stalled, s_count};
reg s_seen;
reg s_released;
reg s_restart;
reg [56:0] s_expected;
initial s_seen = 0;
always @(posedge clk) begin
    s_seen <= 1;
    s_released <= !rst_n;
    s_restart <= restart;
    s_expected <= rst_n ? s_predict : 0;
end

always @* begin
    assert(active == (forced || s_tick));
    assert({evaluate, do_delay, poll_irq} == {s_run, s_sub, s_poll});
    assert(instr == s_word);
    assert(cur_instr == (s_m ? mem_instr : s_word));
    assert(exec_stalled == (forced || (s_m && child_blocked)));
    assert(wdt_fire == s_fire);
    if (s_ok) assert(exec_new == s_child);
    if (s_poll) assert(stall && wait_stall == irq[wait_index]);
    if (s_run && s_wait && s_m)
        assert(!stall && !jump && !wait_stall && irq_set == (8'd1 << s_irq));
    if (!rst_n || (s_seen && s_released)) begin
        assert(!s_state && !held_valid && !held_dir && !held_set && !held_data);
        assert(!isr && !osr && !isr_cnt && osr_cnt == 32);
        assert(!div_cnt && !div_frac && !sync_prev);
    end
    if (rst_n && s_seen) begin
        assert(s_state == s_expected);
        if (s_restart)
            assert(!isr && !isr_cnt && osr_cnt == 32 && !held_valid);
    end
end
