// docs/registers.md, Manchester receive. Check each half of the two-sample
// path separately. q is the phase before a sample, in eighths of a bit.
`default_nettype none
module sample_check(input wire live, x, input wire [10:0] before_s,
                    input wire [12:0] after_s);
    wire prev, seen, last;
    wire [1:0] state;
    wire [2:0] q, alt;
    assign {prev,state,q,seen,alt,last} = before_s;
    wire transition = prev != x;
    wire middle = transition && !seen && (q == 7 || q < 3);
    wire timeout_bit = q == 3 && !seen;
    wire delimiter = state == 1 && middle && last && x && alt >= 6;
    wire bad_repeat = state == 1 && middle && last == x && !delimiter;
    wire [1:0] next_state = after_s[9:8];

    always @* if (live) begin
        assert (after_s[10] == x);
        assert (after_s[12] == delimiter);
        assert (after_s[11] == (state == 2 && middle));
        if (state == 0) begin
            assert (next_state == transition);
            if (transition) assert (after_s[7:0] == {3'd1,1'b1,3'd0,x});
        end else begin
            assert (next_state == (timeout_bit || bad_repeat ? 0 :
                                   delimiter ? 2 : state));
            // Early/late centres correct the phase by one sample.
            assert (after_s[7:5] == (middle && q == 7 ? 3'd1 :
                                     middle && q == 2 ? 3'd2 : q + 3'd1));
            assert (after_s[4] == (q != 3 && (seen || middle)));
            assert (after_s[0] == (middle ? x : last));
            if (state == 1 && middle && x != last && alt < 7)
                assert (after_s[3:1] == alt + 1);
            else assert (after_s[3:1] == alt);
        end
    end
endmodule

module mrx_check(input wire clk, rst_n, on, line, line_s, take);
    wire valid, bit_o, frame, n0, n1, prev, seen, last;
    wire [1:0] st;
    wire [2:0] q, alt;
    wire [12:0] a,b;
    mimic_mrx dut(.clk(clk), .rst_n(rst_n), .on(on), .line(line),
        .line_s(line_s), .take(take), .valid(valid), .bit_o(bit_o),
        .frame(frame), .a(a), .b(b), .st(st), .q(q), .alt(alt),
        .seen(seen), .last(last), .prev(prev), .n0(n0), .n1(n1));
    wire [10:0] state = {prev,st,q,seen,alt,last};
    sample_check first(rst_n, line_s, state, a);
    sample_check second(rst_n, n1, a[10:0], b);
    wire arrived = a[11] || b[11];
    wire start = a[12] || b[12];

    // One solver step per half clock. Reset spans both edges.
    reg phase = 0;
    reg [2:0] warm = 0;
    always @($global_clock) begin
        phase <= !phase;
        assume (clk == phase);
        if (warm < 4) warm <= warm + 1;
        assume (rst_n == (warm >= 3));
        if (warm == 3) assert (!valid && !frame && state == 0);
        if (warm >= 4) begin
            assert (frame == (st == 2));
            assert (st != 3);
            if (clk) begin
                assert (n1 == $past(n0));
                assert (frame == $past(on && b[9:8] == 2));
                assert (st == ($past(on) ? $past(b[9:8]) : 0));
                assert ({prev,q,seen,alt,last} == $past({b[10],b[7:0]}));
                assert (valid == $past(on && (arrived || (valid && !take && !start))));
                if ($past(on && arrived))
                    assert (bit_o == $past(a[11] ? line_s : n1));
                if ($past(valid && !arrived && !take && !start && on))
                    assert (bit_o == $past(bit_o));
`ifdef CROSS_FRAME
                if ($past(valid && !take && on)) assert (valid);
`endif
            end else assert (n0 == $past(line));
            cover (frame && valid && take);
            cover (valid && !frame);
        end
    end
endmodule
