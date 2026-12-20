// Only the external board for a two-state simulator. Represent a resistor
// on a USB line by driving its level when the FPGA releases that pad.
// For resolved drive strengths use SIM=icarus and the original board model.
`timescale 1ns/1ps
`default_nettype none
module tb;
    reg CLOCK_50 = 0;
    reg [3:0] KEY = 4'hf;
    reg [9:0] SW = 0;
    wire [9:0] LEDR;
    wire [35:0] GPIO;
    reg [35:0] drive, drive_en, pull, pull_en;

    always #10 CLOCK_50 = ~CLOCK_50;
    de10_mimic u_dut (.CLOCK_50(CLOCK_50), .KEY(KEY), .SW(SW),
                      .LEDR(LEDR), .GPIO(GPIO));

    genvar k;
    generate
        for (k = 0; k < 36; k = k + 1) begin : pin
            assign GPIO[k] = drive_en[k] ? drive[k] : 1'bz;
            if (k >= 10 && k <= 17)
                assign GPIO[k] = pull_en[k] && !u_dut.uio_oe[k-10] ? pull[k] : 1'bz;
        end
    endgenerate
endmodule
