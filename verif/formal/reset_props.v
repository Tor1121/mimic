// The reset synchroniser of the top level (src/tt_um_tor1121_mimic.v).
//
// The chip's reset pin may be released at any moment, also right at a clock
// edge. So the reset the logic sees is released by the clock, through two
// flip-flops: the first may be caught halfway by a release at the wrong
// moment and gets a whole clock to settle before the second passes its
// value on. What that promises, seen from outside:
//
//   1. while the pin holds the chip in reset, so does the inner reset;
//   2. after the pin is released, the inner reset stays for two more clock
//      edges, not one;
//   3. after those two it is released, and stays released.
//
// A simulation cannot tell two edges from one here: the chip only leaves
// reset a clock sooner and behaves the same from then on. That is why the
// fault "the first flip-flop starts at 1" survived every simulation
// (docs/verification.md, section 8). It does not survive this.
//
// Nothing here is in src/. The script (reset.sby) makes the inner reset
// visible with the proof tool's `expose` command, and takes the core and
// the SPI port as empty boxes: only the top level's own logic is looked at.
`default_nettype none

module reset_check (
    input wire       clk,
    input wire       rst_n,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in,
    input wire       ena
);
    wire [7:0] uo_out, uio_out, uio_oe;
    wire       inner;                       // the reset the logic sees; 0 is "in reset"

    tt_um_tor1121_mimic dut (
        .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
        .ena(ena), .clk(clk), .rst_n(rst_n),
        .rst_ni(inner)                      // made visible by `expose` in reset.sby
    );

    // The chip is in reset when it is switched on; after that the pin may
    // do anything, at any clock. How it was at the last two clock edges:
    reg past_valid = 1'b0;
    reg pin_1 = 1'b0, pin_2 = 1'b0;
    initial assume (!rst_n);
    always @(posedge clk) begin
        past_valid <= 1'b1;
        pin_1 <= rst_n;  pin_2 <= pin_1;
    end

    always @(*) begin
        // 1. (at any moment, not only at a clock edge: the reset is asynchronous)
        if (!rst_n) assert (!inner);
    end
    always @(posedge clk) begin
        if (past_valid) begin
            // 2. the pin was low two edges ago: the inner reset still holds
            if (!pin_2) assert (!inner);
            // 3. the pin has been high at the last two edges and now: released
            if (pin_2 && pin_1 && rst_n) assert (inner);
        end
        cover (past_valid && inner);                       // it does get out of reset
    end
endmodule
