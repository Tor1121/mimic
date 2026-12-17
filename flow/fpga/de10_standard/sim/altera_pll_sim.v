// SPDX-License-Identifier: Apache-2.0
//
// A stand-in for Intel's altera_pll, for simulating the wrapper without
// Quartus: a clock from the requested setting, and "locked" after half a
// microsecond. It has the ports and parameters de10_mimic.v uses and
// nothing else.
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
    localparam real HALF_NS = output_clock_frequency0 == "48.000000 MHz" ? 10.417 :
                              output_clock_frequency0 == "40.000000 MHz" ? 12.500 :
                              output_clock_frequency0 == "20.000000 MHz" ? 25.000 : 20.833;
    always #HALF_NS outclk = ~outclk;
    assign fboutclk = 1'b0;
endmodule
