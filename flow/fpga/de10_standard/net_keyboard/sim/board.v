// SPDX-License-Identifier: Apache-2.0
//
// The board around the FPGA: the oscillator, a button, the switches and the
// header. Outside drivers are strong, resistors weak, as on the bench.
`timescale 1ns/1ps
`default_nettype none

module board;
    reg         CLOCK_50 = 1'b0;
    reg  [3:0]  KEY = 4'hF;
    reg  [9:0]  SW = 10'd0;
    wire [9:0]  LEDR;
    wire [35:0] GPIO;
    reg  [35:0] drive = 36'd0, drive_en = 36'd0;
    reg  [35:0] pull = 36'd0, pull_en = 36'd0;

    always #10 CLOCK_50 = ~CLOCK_50;

    genvar k;
    generate
        for (k = 0; k < 36; k = k + 1) begin : g_pin
            assign GPIO[k] = drive_en[k] ? drive[k] : 1'bz;
            assign (weak1, weak0) GPIO[k] = pull_en[k] ? pull[k] : 1'bz;
        end
    endgenerate

    net_keyboard u_dut (.CLOCK_50(CLOCK_50), .KEY(KEY), .SW(SW), .LEDR(LEDR), .GPIO(GPIO));
endmodule
