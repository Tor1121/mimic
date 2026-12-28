// SPDX-License-Identifier: Apache-2.0
// Directed counterexamples outside the uninterrupted-program theorem.
// Compress idle time to the enabled pulses of the probes. After the fork
// the reference must use its own state, especially through forced issue.
module host(input clk);
    reg [2:0] frame = 0;
    wire run = frame != 0;
    localparam [15:0] NOP = 16'ha042;
    wire [4:0] rtl_pc;
    wire [31:0] state;
    wire [4:0] rtl_delay = state[20:16];
    reg [4:0] pc = 0, delay = 0;
    reg forced = 0, pending = 0;
    reg [15:0] latch = 0;
    reg [5:0] no = 32;
    wire [4:0] new_pc, new_delay;
    wire new_forced, new_pending;
    wire [15:0] new_latch;
    wire [5:0] new_no;
    wire issue;
    reg history_ok = 1;

`ifdef DELAY_TRACE
    // NOP [31], NOP. Stop, force a NOP, then allow one more pulse.
    wire [15:0] fetched = pc == 0 ? 16'hbf42 : NOP;
    wire [15:0] actual_word = rtl_pc == 0 ? 16'hbf42 : NOP;
    wire enabled = frame == 1 || frame == 4;
    wire inject = frame == 2, restart = 0;
    wire stage_ok =
        frame == 2 ? pc == 1 && rtl_pc == 1 && delay == 31 && rtl_delay == 31 :
        frame == 3 ? forced && state[27] && issue && latch == NOP &&
                     delay == 31 && rtl_delay == 0 :
        frame == 4 ? !forced && !state[27] && !issue && pc == 1 && rtl_pc == 1 &&
                     delay == 31 && rtl_delay == 0 : 1;
    wire done = frame == 5;
    wire difference = pc == 1 && rtl_pc == 0 && delay == 30 && rtl_delay == 0;
`else
    // PULL NOBLOCK twice. Restart on the second, with the machine enabled.
    wire [15:0] fetched = 16'h8080, actual_word = 16'h8080;
    wire enabled = frame == 1 || frame == 2;
    wire inject = 0, restart = frame == 2;
    wire stage_ok = frame != 2 || (pc == 1 && rtl_pc == 1 && !issue);
    wire done = frame == 3;
    wire difference = pc == 1 && rtl_pc == 0 && no == 32 && state[13:8] == 32;
`endif

    // Both loops wrap from 1 to 0. These programs use no pins, shifts or
    // EXEC producers. All data registers remain zero, including X on PULL.
    pio_step spec (
        .id(2'b0), .clkdiv(32'h10000), .execctrl(32'h1000),
        .shiftctrl(32'hc0000), .pinctrl(32'h14000000),
        .enabled(enabled), .restart(restart), .restart_div(1'b0),
        .inject(inject), .injected(NOP), .fetched(fetched),
        .pins(32'b0), .tx_word(32'b0), .tx_level(4'b0), .rx_level(4'b0),
        .irq(8'b0), .other_sets(8'b0), .other_clears(8'b0),
        .x(32'b0), .y(32'b0), .isr(32'b0), .osr(32'b0), .ni(6'b0), .no(no),
        .pc(pc), .delay(delay), .waiting(1'b0), .pending(pending),
        .forced(forced), .latch(latch), .remaining(16'b0), .fraction(8'b0),
        .new_pc(new_pc), .new_delay(new_delay), .new_no(new_no), .issue(issue),
        .new_forced(new_forced), .new_pending(new_pending), .new_latch(new_latch)
    );
    mimic_sm dut (
        .clk(clk), .rst_n(run), .en(enabled), .restart(restart), .clkdiv_restart(1'b0),
        .cfg_clkdiv(32'h10000), .cfg_execctrl(32'h1000),
        .cfg_shiftctrl(32'hc0000), .cfg_pinctrl(32'h14000000),
        .cfg_extctrl(32'b0), .cfg_wdt_limit(24'b0),
        .force_valid(inject), .force_instr(NOP), .mem_instr(actual_word),
        .pins(32'b0), .pads_now(16'b0), .irq(8'b0), .tx_level(4'b0), .rx_level(4'b0),
        .tx_data(32'b0), .tx_empty(1'b1), .rx_full(1'b0), .pad_oe(8'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'b0), .cod_idle(1'b0), .cod_manch(1'b0),
        .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .pc_o(rtl_pc), .dbg_state(state)
    );
    always @(posedge clk) begin
        frame <= frame + 1'b1;
        history_ok <= history_ok && stage_ok;
        pc <= new_pc;
        delay <= new_delay;
        no <= new_no;
        pending <= new_pending;
        forced <= new_forced;
        latch <= new_latch;
    end
`ifdef FORMAL
    always @* cover (done && history_ok && difference);
`else
    always @(posedge clk) if (done) begin
        $display("Spec PC=%0d delay=%0d   Verilog PC=%0d delay=%0d",
                 pc, delay, rtl_pc, rtl_delay);
        if ((history_ok && difference) !== 1'b1) $fatal(1, "host exception changed");
        $finish;
    end
`endif
endmodule

`ifndef FORMAL
module replay_host;
    reg clk = 0;
    always #5 clk = ~clk;
    host experiment(clk);
endmodule
`endif
