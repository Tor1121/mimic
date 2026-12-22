// SPDX-License-Identifier: Apache-2.0
// The bus reads the state just before the edge. Pins, FIFO ready and
// interrupts are the outputs settled after that edge.
`timescale 1ns/1ps
`default_nettype none
module compare;
    reg clk = 0, rst_n = 1, we = 0, re = 0;
    reg [6:0] address;
    reg [31:0] wdata, expect_read;
    reg [15:0] pads, expect_out;
    reg [7:0] expect_oe, expect_fifo;
    reg expect_irq;
    wire [31:0] rdata;
    wire [15:0] out;
    wire [7:0] oe, fifo_ready;
    wire irq;
    mimic_core #(.LATCH(0)) chip (
        .clk(clk), .rst_n(rst_n), .h_we(we), .h_re(re), .h_addr(address),
        .h_wdata(wdata), .h_rdata(rdata), .pads_in(pads), .pads_out(out),
        .pads_oe(oe), .fifo_status(fifo_ready), .host_irq(irq)
    );

    integer cycle;
    task automatic check(input [31:0] expected, actual, input string channel);
        if (actual !== expected) begin
            if ((^actual === 1'bx) || (^expected === 1'bx))
                $fatal(1, "D3UNKNOWN %0d %s %08x %08x", cycle, channel, expected, actual);
            $fatal(1, "D3MISS %0d %s %08x %08x", cycle, channel, expected, actual);
        end
    endtask

    reg [127:0] vectors [0:`CYCLES-1];
    reg [4:0] reserved;
    initial begin
        $readmemh("stimulus.hex", vectors);
        for (cycle = 0; cycle < `CYCLES; cycle = cycle + 1) begin
            #1;
            {reserved, rst_n, we, re, address, wdata, pads, expect_read,
             expect_out, expect_oe, expect_fifo, expect_irq} = vectors[cycle];
            if (reserved !== 5'd0 || ^vectors[cycle] === 1'bx || (we && re))
                $fatal(1, "D3BADVECTOR %0d", cycle);
            #3;
            if (re) check(expect_read, rdata, "read");
            #1 clk = 1;
            #4;
            if (rst_n) begin
                check(expect_out, out, "levels");
                check(expect_oe, oe, "directions");
                check(expect_fifo, fifo_ready, "fifo");
                check(expect_irq, irq, "irq");
            end
            #1 clk = 0;
        end
        $display("D3PASS %0d", cycle);
        $finish;
    end
endmodule
`default_nettype wire
