// SPDX-License-Identifier: Apache-2.0
// Replay through the four-machine core. Only the host bus drives setup.
`timescale 1ns/1ps
module replay;
    reg clk = 0, rst_n = 0, we = 0, re = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0;
    wire [31:0] result;
    reg [15:0] word;
    always #5 clk = ~clk;
    mimic_core chip (
        .clk(clk), .rst_n(rst_n), .h_addr(address), .h_wdata(data),
        .h_we(we), .h_re(re), .h_hold(1'b0), .h_got(1'b1), .h_rdata(result), .pads_in(16'b0)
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
        if (!$value$plusargs("word=%h",word)) $fatal(1, "missing word");
        repeat (2) @(negedge clk);
        rst_n = 1;
        write(7'h10, {16'b0,word}); // IMEM_DATA, pointer is zero
        repeat (2) @(negedge clk);
        write(7'h00, 1);           // CTRL, enable only SM0
        address = 7'h02;           // FDEBUG
        #1;
        if (result !== 0 || chip.g_sm[0].cur_instr !== word ||
            chip.tx_empty[0] !== 1 || chip.g_sm[0].pc !== 0 ||
            chip.g_sm[0].d_state[13:8] !== 32 || chip.g_sm[0].r_extctrl !== 0)
            $fatal(1, "wrong starting state");
        if (chip.g_sm[0].u_sm.stall !== 0 || chip.g_sm[0].u_sm.tx_pop !== 0)
            $fatal(1, "unexpected stall or pop");
        @(negedge clk);            // exactly one instruction tick has elapsed
        re = 1;
        #1;
        $display("Verilog PC=%0d OSR=%08h count=%0d delay=%0d FDEBUG=%08h",
            chip.g_sm[0].pc, chip.g_sm[0].d_osr, chip.g_sm[0].d_state[13:8],
            chip.g_sm[0].d_state[20:16], result);
        if (chip.g_sm[0].pc !== 1 || chip.g_sm[0].d_osr !== 0 ||
            chip.g_sm[0].d_state[13:8] !== 0 || chip.g_sm[0].d_state[20:16] !== 31)
            $fatal(1, "unexpected PULL result");
        if (result !== 32'h01000000) $fatal(1, "TXSTALL disagrees with the measurement");
        $finish;
    end
endmodule
