// SPDX-License-Identifier: Apache-2.0
//
// mimic_mrx: the Manchester receiver (10BASE-T Ethernet, 10 Mbit/s).
//
// A bit lasts 100 ns and the sender's clock is not ours: too fast for a
// program to find the bits. This block finds them and hands them, one at a
// time, to a machine's coded `in pins, 1` (mimic_sm).
//
// The line is sampled on both edges of the clock: eight samples a bit at
// 40 MHz. `line_s` is the pad out of the core's two-flop synchroniser (the
// rising edge), `n1` the same pad taken half a clock later. Each clock the
// decoder below is stepped twice, on the two samples in the order they were
// taken.
//
// The decoder (sw/mimic/model.py, mrx_sample, is the same thing line for
// line; verif/ethrx/study.py is where it was tried against a bad line). `q`
// counts the samples of a bit. The edge in the middle of every Manchester
// bit belongs at q = 0 or 1. An edge there, or one sample to either side
// (q = 7, 2), is that edge and gives the bit: the level after it. One sample
// to either side also moves q by one towards the edge; that is how the
// receiver follows the sender's clock. An edge anywhere else is the edge
// between two bits. A bit with no edge in its middle is the end of the frame.
// A frame starts with a 1 after a 1 that follow six or more alternating bits
// (the preamble is 62 of them).

`default_nettype none

module mimic_mrx (
    input  wire clk,
    input  wire rst_n,
    input  wire on,         // CODER_CTRL: MANCH and PAIR_EN
    input  wire line,       // the receive pad, as it is
    input  wire line_s,     // the same pad, out of the synchroniser
    input  wire take,       // a machine takes the bit in this clock
    output reg  valid,      // there is a bit for a machine ...
    output reg  bit_o,      // ... and this is it
    output wire frame       // between the start of a frame and its end
);
    localparam [1:0] IDLE = 2'd0, PRE = 2'd1, DATA = 2'd2;

    reg        n0, n1;
    reg        prev, seen, last;
    reg  [1:0] st;
    reg  [2:0] q, alt;

    // one sample: {a frame starts, a bit, then the state: prev st q seen alt last}
    function [12:0] sample(input [10:0] s, input x);
        reg       s_prev, s_seen, s_last, edg, mid, start, got;
        reg [1:0] s_st;
        reg [2:0] s_q, s_alt;
        begin
            {s_prev, s_st, s_q, s_seen, s_alt, s_last} = s;
            edg   = x ^ s_prev;
            mid   = 1'b0;
            start = 1'b0;
            got   = 1'b0;
            if (s_st == IDLE) begin
                if (edg) begin
                    // the first edge after quiet is taken for the middle of a bit
                    s_st = PRE;  s_q = 3'd1;  s_seen = 1'b1;  s_alt = 3'd0;  s_last = x;
                end
            end else begin
                mid = edg & ~s_seen & (s_q == 3'd7 || s_q <= 3'd2);
                if (s_q == 3'd3) begin
                    // the window for this bit's edge is over
                    if (!s_seen)
                        s_st = IDLE;
                    s_seen = 1'b0;
                end
                if (mid) begin
                    s_seen = 1'b1;
                    if (s_st == DATA)
                        got = 1'b1;
                    else if (x != s_last)
                        s_alt = (s_alt == 3'd7) ? 3'd7 : s_alt + 3'd1;
                    else if (x && s_alt >= 3'd6) begin
                        s_st = DATA;  start = 1'b1;
                    end else
                        s_st = IDLE;
                    s_last = x;
                end
                s_q = s_q + ((mid && s_q == 3'd2) ? 3'd0 : (mid && s_q == 3'd7) ? 3'd2 : 3'd1);
            end
            sample = {start, got, x, s_st, s_q, s_seen, s_alt, s_last};
        end
    endfunction

    wire [12:0] a = sample({prev, st, q, seen, alt, last}, line_s);
    wire [12:0] b = sample(a[10:0], n1);
    wire        start = a[12] | b[12];
    wire        got   = a[11] | b[11];

    // the one flip-flop of the chip on the falling edge
    always @(negedge clk or negedge rst_n) begin
        if (!rst_n)
            n0 <= 1'b0;
        else
            n0 <= line;
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            n1 <= 1'b0;  prev <= 1'b0;  st <= IDLE;  q <= 3'd0;  seen <= 1'b0;
            alt <= 3'd0;  last <= 1'b0;  valid <= 1'b0;  bit_o <= 1'b0;
        end else begin
            n1 <= n0;
            {prev, st, q, seen, alt, last} <= b[10:0];
            if (!on)
                st <= IDLE;
            // a bit not taken before the next one comes is lost
            valid <= on & (got | (valid & ~take & ~start));
            if (got)
                bit_o <= a[11] ? line_s : n1;
        end
    end

    assign frame = (st == DATA);
endmodule

`default_nettype wire
