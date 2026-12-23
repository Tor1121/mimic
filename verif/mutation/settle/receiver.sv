// SPDX-License-Identifier: Apache-2.0
// The two samples, consumption, and the enable may take any values.
// The actual clock register below is driven by unrestricted bus inputs.
module compare(input clk, rst_n, on, line, line_s, take, wr_glob,
               input [6:0] bus_addr, input [31:0] bus_wdata);
    `include "mimic_regs.vh"
    wire mrx_on = on;
    // CLOCK_REGISTER
    wire [2:0] a, b;
    wire [15:0] ga, gb;
    mimic_mrx #(.SUPPORT_48(1)) gold(clk,mrx_clock,rst_n,on,line,line_s,take,a[2],a[1],a[0],ga);
    changed   #(.SUPPORT_48(1)) edit(clk,mrx_clock,rst_n,on,line,line_s,take,b[2],b[1],b[0],gb);
    initial assume (!rst_n);
    // Strengthening assertions, never assumptions. Upper phase is
    // irrelevant while idle or outside tracking. Switching rates requires
    // an off edge, which leaves the decoder idle.
    wire [1:0] state = ga[11:10];
    wire [3:0] age = {ga[6],ga[9:7]};
    always @* begin
        assert (a == b);
        assert (ga[12:0] == gb[12:0]);
        if (state != 0 && mrx_clock[1]) assert (ga[15:13] == gb[15:13]);
        if (state != 0 && mrx_clock == 1) assert (age <= 12);
    end
endmodule
