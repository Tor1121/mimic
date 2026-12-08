// SPDX-License-Identifier: Apache-2.0
//
// The board around the FPGA, as far as the test needs it: the 50 MHz
// oscillator, the push buttons, and the 40-pin header. Each header pin can
// be driven from outside (a Pico's output, a USB host), or only pulled
// (through a resistor), or left alone; the FPGA's own drivers are in
// de10_mimic.v, and Verilog's strengths settle who wins, as on the board.
`timescale 1ns/1ps
`default_nettype none

module tb;
    reg         CLOCK_50 = 1'b0;
    reg  [3:0]  KEY = 4'hF;
    reg  [9:0]  SW = 10'd0;
    wire [9:0]  LEDR;
    wire [35:0] GPIO;
    reg  [35:0] drive = 36'd0, drive_en = 36'd0;    // a strong driver outside the FPGA
    reg  [35:0] pull = 36'd0, pull_en = 36'd0;      // a resistor to a level outside the FPGA

    always #10 CLOCK_50 = ~CLOCK_50;

    genvar k;
    generate
        for (k = 0; k < 36; k = k + 1) begin : g_pin
            assign GPIO[k] = drive_en[k] ? drive[k] : 1'bz;
            assign (weak1, weak0) GPIO[k] = pull_en[k] ? pull[k] : 1'bz;
        end
    endgenerate

    de10_mimic u_dut (.CLOCK_50(CLOCK_50), .KEY(KEY), .SW(SW), .LEDR(LEDR), .GPIO(GPIO));

`ifdef WAVES
    initial begin
        $dumpfile("tb.fst");
        $dumpvars(0, tb);
    end
`endif
endmodule
