`default_nettype none
// Check the arrival rate with arbitrary samples and arbitrary read times.
module traffic(input clk, input line, input second, input take);
    reg ready = 0;
    wire valid;
    wire consume = valid && take;
    mimic_mrx #(.SUPPORT_48(1)) rx(
        .clk(clk), .rate48(2'd2), .rst_n(ready), .on(1'b1),
        .line(line), .line_s(second), .take(take),
        .valid(valid), .bit_o(), .frame()
    );

    // In any interval of C clocks, charge 47 units per bit taken and
    // repay 10 units per clock. A zero discards any earlier credit.
    reg [7:0] debt = 0;
    always @(posedge clk) begin
        ready <= 1;
        if (ready) begin
`ifdef NOMINAL
            if (consume) debt <= debt + 38;
`else
            if (consume) debt <= debt + 37;
`endif
            else if (debt > 10) debt <= debt - 10;
            else debt <= 0;
            assert(debt <= 101);
            cover(debt == 101);
        end
    end
endmodule
