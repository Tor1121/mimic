// SPDX-License-Identifier: Apache-2.0
//
// Mimic on a Terasic DE10-Standard (Cyclone V SoC 5CSXFC6D6F31C6N): the
// chip's top level, unchanged, with its pins on the board's 40-pin GPIO
// header. See README.md in this directory for the wiring.
//
// The chip is built without the cell library here (MIMIC_IHP_CELLS is not
// defined), so its settings and programs are in flip-flops instead of
// latches. The two behave the same at every clock edge (src/mimic_cfg.v).
//
// The version before the switches and LEDR[9:5] compiles in Quartus and ran
// on the board on December 8, 2026 (README.md, "On the board"). With them
// it has been simulated, not yet compiled.
//
//   GPIO[0]   in   HOST_CSN   (chip select from the Pico, low = selected)
//   GPIO[1]   in   HOST_SCK
//   GPIO[2]   in   HOST_MOSI
//   GPIO[3]   out  HOST_MISO
//   GPIO[4]   out  chip GPIO10 out / HOST_IRQ
//   GPIO[10+k]     chip GPIO k, k = 0..7 (bidirectional).  Low speed: GPIO[12] = D+,
//                  GPIO[13] = D-. Full speed swaps D+ and D-.
//                  Ethernet: GPIO[14] = TD+, GPIO[15] = TD-.
//   GPIO[20..24] in   chip GPIO11..15 in
//   GPIO[26], [27]    out  chip GPIO8, GPIO9 out
//   GPIO[28..31] out  chip GPIO12..15 out
//
//   SW[9]     up: chip GPIO11..15 in come from SW[0]..SW[4] instead of the
//             header. For the USB demonstration, where a computer reads them.
//   LEDR[5]   chip GPIO9 out          LEDR[6..9]  chip GPIO12..15 out
//
//   KEY[0]    reset while pressed
//   LEDR[0]   the PLL is locked      LEDR[1]  blinks about once a second: the clock runs
//   LEDR[2]   the chip is out of reset
//   LEDR[3]   the chip is driving at least one of GPIO0..7
//   LEDR[4]   chip select is low (lights up while the host talks)

`default_nettype none

module de10_mimic #(
    // The chip's clock.  24 MHz for the USB device (1.5 Mbit/s is clock / 16),
    // 20 MHz for Ethernet sending (10 Mbit/s is clock / 2), 40 MHz for
    // Ethernet both ways (the receiver takes eight samples of a bit, two a
    // clock).  All three come out of the same PLL setting: 50 MHz * 12 =
    // 600 MHz, / 25 = 24 MHz, / 30 = 20 MHz, / 15 = 40 MHz.
    // The full-speed revision needs 48 MHz (12 Mbit/s, four clocks
    // per bit). Let the PLL choose the ratios for 50 MHz * 24 / 25.
`ifdef MIMIC_48MHZ
    parameter CLOCK = "48.000000 MHz"
`else
    parameter CLOCK = "24.000000 MHz"
`endif
) (
    input  wire        CLOCK_50,
    input  wire [3:0]  KEY,
    input  wire [9:0]  SW,
    output wire [9:0]  LEDR,
`ifdef MIMIC_VGA
    output wire [7:0]  VGA_R, VGA_G, VGA_B,
    output wire        VGA_CLK, VGA_BLANK_N, VGA_SYNC_N, VGA_HS, VGA_VS,
`endif
    inout  wire [35:0] GPIO
);
    wire clk, locked;

    altera_pll #(
        .fractional_vco_multiplier("false"),
        .reference_clock_frequency("50.0 MHz"),
        .operation_mode("direct"),
        .number_of_clocks(1),
        .output_clock_frequency0(CLOCK),
        .phase_shift0("0 ps"),
        .duty_cycle0(50),
        .pll_type("General"),
        .pll_subtype("General")
    ) u_pll (
        .rst(1'b0),
        .refclk(CLOCK_50),
        .outclk(clk),
        .locked(locked),
        .fboutclk(),
        .fbclk(1'b0)
    );

    // reset: while KEY[0] is pressed (it reads low then) or the PLL is not locked
    wire rst_n = KEY[0] & locked;

    wire [7:0] ui_in, uo_out, uio_in, uio_out, uio_oe;

    // two flip-flops on the host's SPI inputs would be redundant: the chip
    // synchronises them itself (src/mimic_spi.v)
    wire [4:0] chip_in = SW[9] ? SW[4:0] : {GPIO[24], GPIO[23], GPIO[22], GPIO[21], GPIO[20]};
    assign ui_in = {chip_in, GPIO[2], GPIO[1], GPIO[0]};

    tt_um_tor1121_mimic u_chip (
        .ui_in(ui_in), .uo_out(uo_out),
        .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
        .ena(1'b1), .clk(clk), .rst_n(rst_n)
    );

    genvar k;
    generate
        for (k = 0; k < 8; k = k + 1) begin : g_pad
            assign GPIO[10 + k] = uio_oe[k] ? uio_out[k] : 1'bz;
            assign uio_in[k]    = GPIO[10 + k];
        end
    endgenerate

    assign GPIO[3]  = uo_out[3];            // HOST_MISO
    assign GPIO[4]  = uo_out[2];
    assign GPIO[26] = uo_out[0];
    assign GPIO[27] = uo_out[1];
    assign GPIO[28] = uo_out[4];
    assign GPIO[29] = uo_out[5];
    assign GPIO[30] = uo_out[6];
    assign GPIO[31] = uo_out[7];

    // inputs and unused pins of the header are left undriven
    assign GPIO[2:0]   = 3'bzzz;
    assign GPIO[9:5]   = 5'bzzzzz;
    assign GPIO[19:18] = 2'bzz;
    assign GPIO[25:20] = 6'bzzzzzz;
    assign GPIO[35:32] = 4'bzzzz;

`ifdef MIMIC_VGA
    // Mirror the seven driven pads. Release means black and inactive sync.
    // Register them together, then sample at the DAC half a clock later.
    reg [6:0] video;
    always @(posedge clk)
        video <= (uio_out[6:0] & uio_oe[6:0]) | (7'h60 & ~uio_oe[6:0]);

    assign VGA_CLK = ~clk;
    assign VGA_SYNC_N = 1'b0;  // separate H/V, no sync on green
    assign {VGA_VS, VGA_HS, VGA_BLANK_N} = video[6:4];
    assign VGA_R = {4{video[0], video[3]}};
    assign VGA_G = {4{video[1], video[3]}};
    assign VGA_B = {4{video[2], video[3]}};
`endif

    reg [24:0] beat;
    always @(posedge clk) beat <= beat + 25'd1;

    assign LEDR[0] = locked;
    assign LEDR[1] = beat[24];
    assign LEDR[2] = rst_n;
    assign LEDR[3] = |uio_oe;
    assign LEDR[4] = ~GPIO[0];
    assign LEDR[5] = uo_out[1];
    assign LEDR[9:6] = uo_out[7:4];
endmodule
