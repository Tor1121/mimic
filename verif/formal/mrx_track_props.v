// SPDX-License-Identifier: Apache-2.0
// Check signed phase error about the expected centre. Each unit is one
// fifth of a sample. There is no assumption on edge spacing or activity.
`default_nettype none
module track_edge(input wire live, level,
                  input wire [10:0] state, input wire [2:0] high,
                  input wire [12:0] result, input wire [2:0] next_high);
    wire [1:0] mode = state[9:8];
    wire [1:0] next_mode = result[9:8];
    wire [5:0] phase = {high,state[7:5]};
    wire [5:0] future = {next_high,result[7:5]};
    wire latched = state[4];
    wire [2:0] alternations = state[3:1];
    wire [5:0] radius = mode == 1 && alternations < 6 ? 18 : 12;
    wire [5:0] distance = phase < 24 ? phase : 48 - phase;
    wire window = distance <= radius;
    wire transition = level != state[10];
    wire midpoint = !latched && transition && window;
    wire finish = !latched && phase > radius && phase <= radius + 5;
    wire mark = midpoint && mode == 1 && level && state[0] && alternations >= 6;
    wire [5:0] ticks = !midpoint || distance <= 4 ? 5 : phase < 24 ? 4 : 6;
    wire [6:0] sum = phase + ticks;

    always @* if (live) begin
        assert (mode != 3 && phase < 48);
        assert (result[10] == level);
        assert (result[11] == (mode == 2 && midpoint));
        assert (result[12] == mark);
        if (mode == 0) begin
            assert (next_mode == transition);
            if (transition) assert (future == 5 && result[4:0] == {4'b1000,level});
        end else begin
            assert (future == (sum >= 48 ? sum - 48 : sum));
            assert (result[4] == (window && (latched || transition)));
            assert (result[0] == (midpoint ? level : state[0]));
            if (finish) assert (next_mode == 0);
            else if (mode == 2 || mark) assert (next_mode == 2);
            else if (midpoint && state[0] == level) assert (next_mode == 0);
            else assert (next_mode == 1);
            if (mode == 1 && midpoint && state[0] != level && alternations < 7)
                assert (result[3:1] == alternations + 1);
            else assert (result[3:1] == alternations);
        end
    end
endmodule

module tracking_check(input wire clk, rst_n, on, line, line_s, take);
    wire valid, bit_o, frame, prev, seen, last, n1;
    wire [1:0] st;
    wire [2:0] q, alt, high, middle, future;
    wire [12:0] a,b;
    mimic_mrx dut(.clk(clk), .rst_n(rst_n), .on(on), .rate48(2'd2),
        .line(line), .line_s(line_s), .take(take), .valid(valid),
        .bit_o(bit_o), .frame(frame), .a(a), .b(b), .prev(prev),
        .seen(seen), .last(last), .st(st), .q(q), .alt(alt), .n1(n1),
        .phase_hi(high), .first_hi(middle), .next_hi(future));
    reg [2:0] warm = 0;
    reg half = 0;
    wire [5:0] time_now = {high,q};
    track_edge first(warm >= 4, line_s, {prev,st,q,seen,alt,last}, high, a, middle);
    track_edge second(warm >= 4, n1, a[10:0], middle, b, future);

    always @($global_clock) begin
        half <= !half;
        assume (clk == half);
        assume (rst_n == (warm >= 3));
        if (warm < 4) warm <= warm + 1;
        if (warm >= 4) begin
            assert (!(a[11] && b[11]));
            if (clk && $past(on && (a[11] || b[11]))) begin
                assert (valid && frame);
                assert (bit_o == $past(a[11] ? line_s : n1));
            end
            cover (frame && a[11] && time_now >= 36 && time_now < 44);
            cover (frame && a[11] && time_now > 4 && time_now <= 12);
            cover (frame && b[11]);
        end
    end
endmodule
