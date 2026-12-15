// docs/registers.md, configuration write timing. Model an accepted write
// at the bus, including the two clocks during which new requests are lost.
`default_nettype none
module cfg_check(input wire clk, rst_n, write, input wire [31:0] data);
    reg setup = 0, go = 0;
    reg [31:0] d;
    wire accepted = write && !setup && !go && rst_n;
    always @(posedge clk) begin
        setup <= accepted;
        go <= setup && rst_n;
        if (accepted) d <= data;
    end

    // Every combination of constant/writable and reset 0/1, in each byte.
    localparam [31:0] MASK = 32'hcccccccc, RESET = 32'haaaaaaaa;
    wire [31:0] latch_q, flop_q;
    mimic_cfg #(.MASK(MASK), .RESET(RESET), .LATCH(1)) l
        (clk, rst_n, setup, go, d, latch_q);
    mimic_cfg #(.MASK(MASK), .RESET(RESET), .LATCH(0)) f
        (clk, rst_n, setup, go, d, flop_q);

    reg [31:0] expected, pending;
    reg live = 0;
    initial assume (!rst_n);
    always @(posedge clk) begin
        live <= 1;
        if (live) assume (rst_n);
        if (!rst_n) expected <= RESET;
        else if (setup) expected <= pending;
        if (accepted) pending <= (data & MASK) | (RESET & ~MASK);
        if (live) begin
            assert (flop_q == expected);
            assert (latch_q == expected);
            if (setup) assert (pending == ((d & MASK) | (RESET & ~MASK)));
            cover (go && write && latch_q != RESET);
            cover (!go && !setup && latch_q != RESET);
        end
    end
endmodule
