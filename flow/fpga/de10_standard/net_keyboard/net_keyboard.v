// SPDX-License-Identifier: Apache-2.0
//
// A keyboard that is typed on over Ethernet, on a Terasic DE10-Standard. The
// chip inside is ../../../../src, unchanged. Around it are the pins of
// ../de10_mimic.v and two things that are NOT in the chip:
//
//   1  Ethernet link pulses. An adapter keeps a 10BASE-T link up only while
//      somebody sends it a 100 ns pulse every 16 ms. All four of the chip's
//      machines are busy here, so this file sends them on the two transmit
//      wires, and only while the chip leaves both of those wires alone.
//      In a product the Ethernet line chip does this.
//   2  SW[8] up disconnects the host's four wires inside the FPGA. An
//      unplugged Pico leaves them floating, and must not be fed through
//      them either. Chip select is then high and MISO is not driven.
//
//   SW[8]     up: no host                    KEY[0]    reset while pressed
//   LEDR[0]   the PLL is locked              LEDR[1]   blinks: the clock runs
//   LEDR[2]   the chip is out of reset       LEDR[3]   USB answers going out
//   LEDR[4]   chip select is low, at the chip
//   LEDR[8]   the host is cut off            LEDR[9]   link pulses are being sent
//
// The header's pins are listed in README.md.

`default_nettype none

module net_keyboard (
    input  wire        CLOCK_50,
    input  wire [3:0]  KEY,
    input  wire [9:0]  SW,
    output wire [9:0]  LEDR,
    inout  wire [35:0] GPIO
);
    wire clk, locked;

    altera_pll #(
        .fractional_vco_multiplier("false"),
        .reference_clock_frequency("50.0 MHz"),
        .operation_mode("direct"),
        .number_of_clocks(1),
        .output_clock_frequency0("48.000000 MHz"),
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

    wire rst_n = KEY[0] & locked;
    wire alone = SW[8];

    wire [7:0] ui_in, uo_out, uio_in, uio_out, uio_oe;

    assign ui_in[0]   = GPIO[0] | alone;        // chip select, high = not selected
    assign ui_in[1]   = GPIO[1] & ~alone;
    assign ui_in[2]   = GPIO[2] & ~alone;
    assign ui_in[7:3] = GPIO[24:20];
    assign GPIO[3]    = alone ? 1'bz : uo_out[3];

    tt_um_tor1121_mimic u_chip (
        .ui_in(ui_in), .uo_out(uo_out),
        .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
        .ena(1'b1), .clk(clk), .rst_n(rst_n)
    );

    // One pulse every 768000 clocks = 16 ms, the standard's nominal gap (8 to
    // 24 ms are allowed). Five clocks = 104 ns.
    reg [19:0] gap;
    reg        pulse;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            gap   <= 20'd0;
            pulse <= 1'b0;
        end else begin
            gap   <= gap == 20'd767999 ? 20'd0 : gap + 20'd1;
            pulse <= gap < 20'd5;
        end
    wire quiet = ~|uio_oe[5:4];                 // the chip leaves the pair alone

    genvar k;
    generate
        for (k = 0; k < 8; k = k + 1) begin : g_pad
            if (k == 4)
                assign GPIO[14] = uio_oe[4] ? uio_out[4] : quiet ? pulse : 1'bz;
            else if (k == 5)
                assign GPIO[15] = uio_oe[5] ? uio_out[5] : quiet ? 1'b0 : 1'bz;
            else
                assign GPIO[10 + k] = uio_oe[k] ? uio_out[k] : 1'bz;
            assign uio_in[k] = GPIO[10 + k];
        end
    endgenerate

    // Everything else on the header is left undriven.
    assign GPIO[2:0]   = 3'bzzz;
    assign GPIO[9:4]   = 6'bzzzzzz;
    assign GPIO[35:18] = 18'bz;

    reg [24:0] beat;
    always @(posedge clk) beat <= beat + 25'd1;

    // An answer lasts microseconds: stretch it to 87 ms or more for the eye.
    reg [22:0] glow;
    always @(posedge clk or negedge rst_n)
        if (!rst_n)            glow <= 23'd0;
        else if (|uio_oe[3:2]) glow <= {23{1'b1}};
        else if (|glow)        glow <= glow - 23'd1;

    assign LEDR[0]   = locked;
    assign LEDR[1]   = beat[24];
    assign LEDR[2]   = rst_n;
    assign LEDR[3]   = glow[22];
    assign LEDR[4]   = ~ui_in[0];
    assign LEDR[7:5] = 3'b000;
    assign LEDR[8]   = alone;
    assign LEDR[9]   = quiet & rst_n;
endmodule
`default_nettype wire
