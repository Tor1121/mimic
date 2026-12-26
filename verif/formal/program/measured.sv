// SPDX-License-Identifier: Apache-2.0
// Observe one enabled tick of the full core and the written step at PC 0.
`timescale 1ns/1ps
module measured_replay #(parameter [1:0] ID = 0);
    reg clk = 0, rst_n = 0, we = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0, execctrl, pinctrl;
    reg [15:0] word;
    always #5 clk = ~clk;
    mimic_core chip (
        .clk(clk), .rst_n(rst_n), .h_addr(address), .h_wdata(data),
        .h_we(we), .h_re(1'b0), .pads_in(16'b0)
    );

    `define SM chip.g_sm[ID]
    wire push, stall, txstall, waiting;
    wire [4:0] pc, delay;
    wire [7:0] raised;
    wire [31:0] mask, levels;
    pio_step spec (
        .id(ID), .clkdiv(`SM.r_clkdiv), .execctrl(`SM.r_execctrl),
        .shiftctrl(`SM.r_shiftctrl), .pinctrl(`SM.r_pinctrl),
        .enabled(chip.sm_enable[ID]), .restart(chip.ctrl_restart[ID]),
        .restart_div(chip.ctrl_div_restart[ID]), .inject(`SM.force_v), .injected(16'b0),
        .fetched(`SM.mem_instr), .pins(`SM.u_sm.pins), .irq(chip.irq),
        .other_sets(8'b0), .other_clears(8'b0),
        .tx_word(`SM.tx_rdata), .tx_level(`SM.txl), .rx_level(`SM.rxl),
        .x(`SM.d_x), .y(`SM.d_y), .isr(`SM.d_isr), .osr(`SM.d_osr),
        .ni(`SM.d_state[5:0]), .no(`SM.d_state[13:8]), .pc(`SM.pc),
        .delay(`SM.d_state[20:16]), .waiting(`SM.d_state[26]),
        .pending(`SM.d_state[25]), .forced(`SM.d_state[27]),
        .latch(`SM.u_sm.exec_instr), .remaining(`SM.u_sm.div_cnt),
        .fraction(`SM.u_sm.div_frac), .push(push), .stall(stall), .tx_stall(txstall),
        .new_pc(pc), .new_delay(delay), .new_waiting(waiting), .raise_irq(raised),
        .level_mask(mask), .levels(levels)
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

    wire side = word == 16'hd924;
    wire irq_case = side || word == 16'hdf21;
    wire [7:0] flag = side ? 8'h10 : irq_case ? 8'h02 : 0;
    wire pull = word == 16'h9fa8;
    initial begin
        if (!$value$plusargs("word=%h", word) || !$value$plusargs("execctrl=%h", execctrl) ||
            !$value$plusargs("pinctrl=%h", pinctrl)) $fatal(1, "missing inputs");
        repeat (2) @(negedge clk);
        rst_n = 1;
        write(7'h6a, 32'h40);
        write(7'h10, word);
        repeat (2) @(negedge clk);
        write(7'h21 + 16*ID, execctrl);
        repeat (2) @(negedge clk);
        write(7'h25 + 16*ID, pinctrl);
        repeat (2) @(negedge clk);
        write(0, 16 << ID); // restart while stopped
        write(0, 1 << ID);
        #1;
        if ({chip.pio_compat,`SM.pc,`SM.mem_instr,`SM.d_state,`SM.r_extctrl,`SM.txl,`SM.rxl,chip.irq}
            !== {8'h40,5'd0,word,32'h2000,32'd0,4'd0,4'd0,8'd0})
            $fatal(1, "wrong starting state");
        $display("     Spec    push=%b stall=%b txstall=%b PC=%0d delay=%0d waiting=%b IRQ=%h",
                 push, stall, txstall, pc, delay, waiting, raised);
        if ({push,stall,txstall,pc,delay,waiting} !==
            {1'b0,irq_case,1'b0,irq_case ? 5'd0 : 5'd1,irq_case ? 5'd0 : 5'd31,irq_case})
            $fatal(1, "reference prediction changed");
        if (raised !== flag || mask !== side || (levels & mask) !== mask ||
            `SM.pm !== mask || (`SM.pv & mask) !== mask)
            $fatal(1, "unexpected IRQ or side-set");
        $write("     Verilog push=%b stall=%b txstall=%b ", `SM.sm_push, `SM.u_sm.stall, chip.sm_txstall[ID]);
        if ({`SM.sm_push,`SM.u_sm.stall,chip.sm_txstall[ID],`SM.sm_pop} !==
            {word == 16'h9f30,pull,pull,1'b0}) $fatal(1, "unexpected action");
        if (`SM.sm_push && `SM.sm_push_data !== 0) $fatal(1, "unexpected push data");
        @(negedge clk);
        $display("PC=%0d delay=%0d waiting=%b IRQ=%h pads=%h",
                 `SM.pc, `SM.d_state[20:16], `SM.d_state[26], chip.irq, chip.pads_out);
        if (`SM.pc !== !pull || `SM.d_state[20:16] !== (pull ? 0 : side ? 1 : 31) ||
            `SM.d_state[26] !== irq_case || chip.irq !== flag ||
            chip.pads_out !== side || `SM.rxl !== (word == 16'h9f30))
            $fatal(1, "unexpected successor");
        $finish;
    end
    `undef SM
endmodule
