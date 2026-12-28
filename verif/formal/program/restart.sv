// SPDX-License-Identifier: Apache-2.0
// Reach the two-step machine witness through the unmodified four-machine
// core's register bus. Setup takes longer than the measured instruction.
`timescale 1ns/1ps
module restart_replay;
    reg clk = 0, rst_n = 0, we = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0;
    wire [31:0] result;
    always #5 clk = ~clk;

    mimic_core chip (
        .clk(clk), .rst_n(rst_n), .h_addr(address), .h_wdata(data),
        .h_we(we), .h_re(1'b0), .h_hold(1'b0), .h_got(1'b1), .h_rdata(result), .pads_in(16'b0)
    );

    // Observe the checker on exactly the same inputs and pre-edge state.
    // The checker never drives the core.
    `define SM chip.g_sm[0]
    wire predicted_pop;
    wire [31:0] predicted_osr;
    wire [5:0] predicted_count;
    wire [4:0] predicted_pc;
    pio_step spec (
        .id(2'b0), .clkdiv(`SM.r_clkdiv), .execctrl(`SM.r_execctrl),
        .shiftctrl(`SM.r_shiftctrl), .pinctrl(`SM.r_pinctrl),
        .enabled(chip.sm_enable[0]), .restart(chip.ctrl_restart[0]),
        .restart_div(chip.ctrl_div_restart[0]), .inject(1'b0), .injected(16'b0),
        .fetched(`SM.mem_instr), .pins(`SM.u_sm.pins), .irq(chip.irq),
        .other_sets(8'b0), .other_clears(8'b0),
        .tx_word(`SM.tx_rdata), .tx_level(`SM.txl), .rx_level(`SM.rxl),
        .x(`SM.d_x), .y(`SM.d_y), .isr(`SM.d_isr), .osr(`SM.d_osr),
        .ni(`SM.d_state[5:0]), .no(`SM.d_state[13:8]), .pc(`SM.pc),
        .delay(`SM.d_state[20:16]), .waiting(`SM.d_state[26]),
        .pending(`SM.d_state[25]), .forced(`SM.d_state[27]),
        .latch(`SM.u_sm.exec_instr), .remaining(`SM.u_sm.div_cnt),
        .fraction(`SM.u_sm.div_frac), .pop(predicted_pop), .new_osr(predicted_osr),
        .new_no(predicted_count), .new_pc(predicted_pc)
    );

    task write(input [6:0] addr, input [31:0] value);
        begin
            address = addr;
            data = value;
            we = 1;
            @(negedge clk);
            we = 0;
        end
    endtask

    initial begin
        repeat (2) @(negedge clk);
        rst_n = 1;
        write(7'h10, 16'h80a0);   // IMEM_DATA, PULL BLOCK at PC 0
        repeat (511) @(negedge clk);
        write(7'h20, 32'h04000000); // CLKDIV = 1024
        repeat (511) @(negedge clk);
        write(7'h26, 1);           // TXF
        repeat (511) @(negedge clk);
        write(7'h00, 32'h100);     // restart divider while disabled
        repeat (511) @(negedge clk);
        write(7'h00, 1);           // enable halfway to the next tick
        repeat (511) @(negedge clk);
        @(negedge clk);           // 1024 clocks from the disabled pulse
        data = 32'h11;             // CTRL, keep enabled and restart SM0
        we = 1;
        #1;
        if ({chip.sm_enable,chip.ctrl_restart,`SM.r_extctrl,`SM.u_sm.div_cnt,
              `SM.pc,`SM.mem_instr,`SM.txl,`SM.tx_rdata,`SM.d_osr,`SM.d_state}
             !== {4'd1,4'd1,32'd0,16'd0,5'd0,16'h80a0,4'd1,32'd1,32'd0,32'h2000})
            $fatal(1, "did not reach the saved pre-state");
        $display("Reference prediction pop=%0d PC=%0d OSR=%0d count=%0d", predicted_pop,
                 predicted_pc, predicted_osr, predicted_count);
        if ({predicted_pop,predicted_pc,predicted_osr,predicted_count}
             !== {1'b0,5'd0,32'd0,6'd32})
            $fatal(1, "checker prediction changed");
        if (`SM.sm_pop !== 1 || `SM.u_sm.stall !== 0)
            $fatal(1, "unexpected pop or stall request");
        @(negedge clk);
        we = 0;
        $display("Verilog pop=1 PC=%0d OSR=%0d count=%0d TX level=%0d",
                 `SM.pc, `SM.d_osr, `SM.d_state[13:8], `SM.txl);
        if ({`SM.pc,`SM.d_osr,`SM.d_state[13:8],`SM.txl}
             !== {5'd1,32'd1,6'd32,4'd0})
            $fatal(1, "saved difference was not reproduced");
        $finish;
    end
    `undef SM
endmodule
