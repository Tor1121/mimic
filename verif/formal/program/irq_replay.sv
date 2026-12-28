// SPDX-License-Identifier: Apache-2.0
// The same bus setup as irq_side.py. Observe the real priority merge.
// Pin zero has no feedback into these programs, so only the alternative
// pin latch needs independent state after the first differing request.
`timescale 1ns/1ps
module irq_replay;
    reg clk = 0, rst_n = 0, we = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0;
    reg [38:0] setup [0:9];
    reg dirs, control, predicted = 0;
    string path;
    integer i;
    always #5 clk = ~clk;
    mimic_core chip (
        .clk(clk), .rst_n(rst_n), .h_addr(address), .h_wdata(data),
        .h_we(we), .h_re(1'b0), .h_hold(1'b0), .h_got(1'b1), .pads_in(16'b0)
    );

    `define SM chip.g_sm[1]
    wire [31:0] pm, pv, dm, dv;
    pio_step spec (
        .id(2'd1), .clkdiv(`SM.r_clkdiv), .execctrl(`SM.r_execctrl),
        .shiftctrl(`SM.r_shiftctrl), .pinctrl(`SM.r_pinctrl),
        .enabled(chip.sm_enable[1]), .restart(1'b0), .restart_div(1'b0),
        .inject(1'b0), .injected(16'b0), .fetched(`SM.mem_instr),
        .pins(`SM.u_sm.pins), .irq(chip.irq), .other_sets(8'b0), .other_clears(8'b0),
        .tx_word(`SM.tx_rdata), .tx_level(`SM.txl), .rx_level(`SM.rxl),
        .x(`SM.d_x), .y(`SM.d_y), .isr(`SM.d_isr), .osr(`SM.d_osr),
        .ni(`SM.d_state[5:0]), .no(`SM.d_state[13:8]), .pc(`SM.pc),
        .delay(`SM.d_state[20:16]), .waiting(`SM.d_state[26]),
        .pending(`SM.d_state[25]), .forced(`SM.d_state[27]),
        .latch(`SM.u_sm.exec_instr), .remaining(`SM.u_sm.div_cnt),
        .fraction(`SM.u_sm.div_frac), .level_mask(pm), .levels(pv),
        .dir_mask(dm), .directions(dv)
    );
    wire low = dirs ? chip.f_dirs_mask[0] : chip.f_pins_mask[0];
    wire high = dirs ? chip.f_dirs_mask[8] : chip.f_pins_mask[16];
    wire spec_write = dirs ? dm[0] : pm[0];
    initial begin
        if (!$value$plusargs("setup=%s", path) || !$value$plusargs("dirs=%d", dirs) ||
            !$value$plusargs("control=%d", control)) $fatal(1, "missing case");
        $readmemh(path, setup);
        repeat (2) @(negedge clk);
        rst_n = 1;
        for (i=0; i<10; i=i+1) begin
            {address,data} = setup[i];
            we = 1;
            @(negedge clk);
            we = 0;
            repeat (2) @(negedge clk);
        end
        address = 0;
        data = 'h303;
        we = 1;
        @(negedge clk);
        we = 0;
        for (i=0; i<10; i=i+1) begin
            if (low !== (i == 5) || high !== (i <= 7) ||
                spec_write !== (i == 0 || (control && i <= 7)))
                $fatal(1, "wrong write requests at tick %0d", i);
            if (low) predicted = dirs ? chip.f_dirs_val[0] : chip.f_pins_val[0];
            if (spec_write) predicted = dirs ? dv[0] : pv[0];
            @(negedge clk);
            if ({chip.pads_oe,chip.pads_out} !== {7'd0,dirs,15'd0,!dirs} ||
                predicted !== (i < 5 || control)) $fatal(1, "wrong latch at tick %0d", i);
        end
        if ({chip.g_sm[0].pc,`SM.pc,chip.irq} !== {5'd3,5'd5,8'd0})
            $fatal(1, "machines did not park after release");
        $display("Verilog latch=1   Spec latch=%b", predicted);
        $finish;
    end
    `undef SM
endmodule
