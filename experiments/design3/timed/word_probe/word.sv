// SPDX-License-Identifier: Apache-2.0
// Exercise only the original memory model with one vector path.
`timescale 1ps/1ps
`default_nettype none
module words;
    localparam integer COUNT = 32;
    reg [15:0] pattern[0:COUNT-1];
    reg [15:0] data;
    reg [9:0] addr;
    reg clk = 0, write = 1;
    wire [15:0] word;
    RM_IHPSG13_1P_1024x16_c2_bm_bist dut (
        .A_CLK(clk), .A_MEN(1'b1), .A_WEN(write), .A_REN(!write), .A_ADDR(addr),
        .A_DIN(data), .A_DLY(1'b1), .A_DOUT(word), .A_BM(16'hffff),
        .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0),
        .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0), .A_BIST_ADDR(10'b0),
        .A_BIST_DIN(16'b0), .A_BIST_BM(16'b0)
    );
    integer i;
    time tick;
    initial begin
        $sdf_annotate("read.sdf", dut);
        $readmemh("pattern.hex", pattern);
        for (i = 0; i < COUNT; i = i+1) begin
            addr = i[9:0];
            data = pattern[i];
            #10417 clk = 1;
            #10417 clk = 0;
        end
        write = 0;
        for (i = 0; i < COUNT; i = i+1) begin
            addr = i[9:0];
            #10417 tick = $time;
            clk = 1;
            #10417 clk = 0;
            if (word !== pattern[i]) $fatal(1, "Read %d expected %h got %h", i, pattern[i], word);
        end
        $display("READS %0d", COUNT);
    end
    always @(word)
        if (!write) $display("CHANGE %0d %04h %0d", i, word, $time - tick);
endmodule
