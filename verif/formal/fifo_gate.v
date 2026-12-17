// SPDX-License-Identifier: Apache-2.0
// Functional model of the library's positive-edge integrated clock gate.
// The enable is transparent throughout the low phase. Setup and hold
// on GATE are separate timing checks on the physical design.
module sg13cmos5l_lgcp_1(input wire CLK, GATE, output wire GCLK);
    reg held;
    always @* if (!CLK) held = GATE;
    assign GCLK = CLK & held;
endmodule
