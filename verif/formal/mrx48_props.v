// SPDX-License-Identifier: Apache-2.0
// A 48 MHz half clock is one sample. Check the receive contract on
// both samples. The input can even contain extra edges before sample 7.
`default_nettype none
module age_check(input wire active, level, input wire [10:0] old,
                 input wire [12:0] result);
    wire [1:0] mode = old[9:8];
    wire [1:0] next_mode = result[9:8];
    wire [3:0] elapsed = {old[4],old[7:5]};
    wire [3:0] next_age = {result[4],result[7:5]};
    wire edge_now = old[10] != level;
    wire expect_bit = mode == 2 && elapsed >= 7 && edge_now;
    wire valid_mark = mode == 1 && old[0] && level && old[3:1] >= 6;

    always @* if (active) begin
        assert (result[10] == level);
        assert (mode <= 2);
        if (mode != 0) assert (elapsed > 0 && elapsed <= 12);
        assert (result[11] == expect_bit);
        assert (result[12] == (valid_mark && edge_now && elapsed >= 7));
        if (mode == 0) begin
            assert (next_mode == (edge_now ? 1 : 0));
            if (edge_now) assert (next_age == 1 && result[3:0] == {3'd0,level});
        end else if (elapsed < 7 || !edge_now) begin
            assert (result[3:0] == old[3:0]);
            assert (next_mode == (elapsed == 12 ? 0 : mode));
            assert (next_age == elapsed + 1);
        end else begin
            assert (next_age == 1 && result[0] == level);
            if (mode == 2 || valid_mark) assert (next_mode == 2);
            else if (old[0] == level) assert (next_mode == 0);
            else begin
                assert (next_mode == 1);
                assert (result[3:1] == (old[3:1] < 7 ? old[3:1] + 1 : 7));
            end
        end
    end
endmodule

module receive_check(input wire clk, rst_n, on, line, line_s, take);
    wire valid, bit_o, frame, prev, seen, last, n1;
    wire [1:0] st;
    wire [2:0] q, alt;
    wire [12:0] a, b;
    mimic_mrx dut(.clk(clk), .rst_n(rst_n), .on(on), .rate48(1'b1),
        .line(line), .line_s(line_s), .take(take), .valid(valid),
        .bit_o(bit_o), .frame(frame), .a(a), .b(b), .prev(prev),
        .seen(seen), .last(last), .st(st), .q(q), .alt(alt), .n1(n1));
    reg [2:0] warm = 0;
    reg phase = 0;
    age_check first(warm >= 4, line_s, {prev,st,q,seen,alt,last}, a);
    age_check second(warm >= 4, n1, a[10:0], b);

    always @($global_clock) begin
        phase <= !phase;
        assume (clk == phase);
        assume (rst_n == (warm >= 3));
        if (warm < 4) warm <= warm + 1;
        if (warm >= 4) begin
            assert (!(a[11] && b[11]));
            if (clk && $past(on && (a[11] || b[11]))) begin
                assert (valid && frame);
                assert (bit_o == $past(a[11] ? line_s : n1));
            end
            cover (frame && a[11]);
            cover (frame && b[11]);
            cover (frame && b[9:8] == 0);
        end
    end
endmodule
