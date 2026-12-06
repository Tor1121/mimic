// SPDX-License-Identifier: Apache-2.0
//
// A stand-in for Intel's altera_pll, for simulating the wrapper without
// Quartus: a 24 MHz clock from nowhere, and "locked" after half a
// microsecond. It has the ports and parameters de10_mimic.v uses and
// nothing else. (For the 20 MHz setting, change the two delays.)
`timescale 1ns/1ps
`default_nettype none

module altera_pll #(
    parameter fractional_vco_multiplier = "false",
    parameter reference_clock_frequency = "50.0 MHz",
    parameter operation_mode = "direct",
    parameter number_of_clocks = 1,
    parameter output_clock_frequency0 = "24.000000 MHz",
    parameter phase_shift0 = "0 ps",
    parameter duty_cycle0 = 50,
    parameter pll_type = "General",
    parameter pll_subtype = "General"
) (
    input  wire rst,
    input  wire refclk,
    output reg  outclk,
    output reg  locked,
    output wire fboutclk,
    input  wire fbclk
);
    initial begin
        outclk = 1'b0;
        locked = 1'b0;
        #500 locked = 1'b1;
    end
    always #20.833 outclk = ~outclk;
    assign fboutclk = 1'b0;
endmodule
