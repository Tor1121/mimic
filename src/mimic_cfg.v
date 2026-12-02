// SPDX-License-Identifier: Apache-2.0
//
// mimic_cfg: a register written only by the host, through the write
// sequencer of mimic_core.
//
// The sequencer presents the word on `d` and holds it for three clocks. In
// the first (`setup`) nothing happens; in the second (`go`) the register takes
// the word; in the third the word is still there.
//
// With LATCH = 1 the storage is a transparent latch that is open while `go`
// is high. That is safe because `d` does not move while the latch is open or
// closing, and because `go` is a decode of signals that do not move ANDed
// with one flip-flop output, so it rises once and falls once. With LATCH = 0
// the storage is a flip-flop loaded at the end of the set-up clock. The two
// behave the same at every clock edge; the build for the chip uses latches,
// everything else (FPGA, plain RTL simulation) can use either.
//
// Why bother: a latch costs 27 um^2 in this library. A flip-flop that keeps
// its value costs 49 um^2, plus an 18 um^2 multiplexer to feed its output
// back, plus, in practice, a 16 um^2 delay cell because that feedback path is
// too short for the hold margin the flow asks for.
//
// The latch is the library's own cell with an asynchronous reset, written
// out by name (define MIMIC_IHP_CELLS), not inferred. An inferred latch with
// a reset becomes a plain latch with the reset multiplexed into its data and
// enable, and for a bit whose reset value is 1 the data and the enable then
// change together when reset is released. The cell resets to 0; a bit whose
// reset value is 1 is stored inverted.
//
// MASK marks the bits that exist; the others read as their RESET value.

`default_nettype none

module mimic_cfg #(
    parameter W = 32,
    parameter [W-1:0] RESET = {W{1'b0}},
    parameter [W-1:0] MASK  = {W{1'b1}},
    parameter LATCH = 1
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         setup,
    input  wire         go,
    input  wire [W-1:0] d,
    output wire [W-1:0] q
);
    genvar i;
    generate
        for (i = 0; i < W; i = i + 1) begin : g_bit
            if (!MASK[i]) begin : g_const
                assign q[i] = RESET[i];
            end else if (LATCH) begin : g_latch
                wire l;
`ifdef MIMIC_IHP_CELLS
                sg13cmos5l_dlhrq_1 u_latch (
                    .D(d[i] ^ RESET[i]), .GATE(go), .RESET_B(rst_n), .Q(l));
`else
                // the same thing for a simulator without the cell library
                reg m;
                /* verilator lint_off LATCH */
                always @* begin
                    if (!rst_n)
                        m = 1'b0;
                    else if (go)
                        m = d[i] ^ RESET[i];
                end
                /* verilator lint_on LATCH */
                assign l = m;
`endif
                assign q[i] = l ^ RESET[i];
            end else begin : g_flop
                reg r;
                always @(posedge clk or negedge rst_n) begin
                    if (!rst_n)
                        r <= RESET[i];
                    else if (setup)
                        r <= d[i];
                end
                assign q[i] = r;
            end
        end
    endgenerate

    wire _unused = &{clk, setup, 1'b0};
endmodule

`default_nettype wire
