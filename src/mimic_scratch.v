// EXPERIMENT (branch exp/sram-spike; not for main).
//
// The question this answers is physical, not logical: does the chip as it
// is still place, route and pass the checks with one of IHP's SRAM macros
// in its block, and what does the macro cost in wiring and in time?
//
// So the macro is given something real to do and nothing that touches the
// chip: an address counter and a shift register write a pattern into it
// and read it back into sixteen flip-flops. Forty-odd wires run between
// this block and the macro's pins, as they would for a real use; none run
// to the rest of the chip, which is therefore the chip of main. `keep`
// stops synthesis from removing what has no way out.
`default_nettype none

module mimic_scratch (
    input wire clk,
    input wire rst_n
);
    (* keep *) reg  [9:0]  addr;
    (* keep *) reg  [15:0] pattern;
    (* keep *) reg         phase;       // 0: write the word, 1: read it back
    (* keep *) reg  [15:0] seen;
    (* keep *) wire [15:0] q;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            addr    <= 10'd0;
            pattern <= 16'hACE1;
            phase   <= 1'b0;
            seen    <= 16'd0;
        end else begin
            phase <= ~phase;
            if (phase) begin
                addr    <= addr + 10'd1;
                pattern <= {pattern[14:0], pattern[15] ^ pattern[13] ^ pattern[12] ^ pattern[10]};
            end
            seen <= q ^ {seen[14:0], seen[15]};
        end
    end

    (* keep *) RM_IHPSG13_1P_1024x16_c2_bm_bist u_sram (
        .A_CLK(clk),
        .A_MEN(rst_n),
        .A_WEN(~phase),
        .A_REN(phase),
        .A_ADDR(addr),
        .A_DIN(pattern),
        .A_DLY(1'b1),
        .A_DOUT(q),
        .A_BM(16'hFFFF),
        .A_BIST_CLK(1'b0),
        .A_BIST_EN(1'b0),
        .A_BIST_MEN(1'b0),
        .A_BIST_WEN(1'b0),
        .A_BIST_REN(1'b0),
        .A_BIST_ADDR(10'b0),
        .A_BIST_DIN(16'b0),
        .A_BIST_BM(16'b0)
    );
endmodule
