// SPDX-License-Identifier: Apache-2.0
//
// Manchester receiver for 10BASE-T. The machine reads one bit at a time.
// Each rising edge processes two samples in order. At 40 MHz there are
// eight samples per bit. At 48 MHz there are 9.6. See the timing notes
// after sample() and the matching decoder in sw/mimic/model.py.
//
// The phase setting changes only while the receiver is off. The default
// parameter keeps the original 40 MHz decoder for standalone instances.
//
// The sample function is combinational.
`default_nettype none

module mimic_mrx #(
    parameter SUPPORT_48 = 0
) (
    input  wire clk,
    input  wire [1:0] rate48,     // selects the receive window, never the clock itself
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

    reg  [2:0] phase_hi;

    // One sample. The low 13 result bits also serve the original decoder.
    function [15:0] sample(input [10:0] s, input x, input fast,
                           input track, input [2:0] upper);
        reg [5:0] phase, advance;
        reg [2:0] high_bits;
        reg       acquire, outside, early, late;

        reg [3:0] age;
        reg       s_prev, s_seen, s_last, edg, mid, start, got;
        reg [1:0] s_st;
        reg [2:0] s_q, s_alt;
        begin
            {s_prev, s_st, s_q, s_seen, s_alt, s_last} = s;
            age   = {s_seen, s_q};
            phase = {upper, s_q};
            high_bits = track ? upper : 3'd0;
            edg   = x ^ s_prev;
            mid   = 1'b0;
            start = 1'b0;  got = 1'b0;
            if (s_st == IDLE) begin
                if (edg) begin
                    // The first edge after quiet marks the middle of a bit.
                    s_st = PRE;  s_seen = ~fast;  s_alt = 3'd0;  s_last = x;
                    s_q = track ? 3'd5 : 3'd1;  high_bits = 3'd0;
                end
            end else begin
                mid = edg & ~s_seen & (s_q == 3'd7 || s_q <= 3'd2);
                if (track) begin
                    acquire = s_st == PRE && s_alt < 3'd6;
                    outside = acquire ? (phase > 6'd18 && phase < 6'd30)
                                      : (phase > 6'd12 && phase < 6'd36);
                    mid = edg && !s_seen && !outside;
                    if (outside) begin
                        if (!s_seen && (acquire ? phase <= 6'd23 : phase <= 6'd17))
                            s_st = IDLE;
                        s_seen = 1'b0;
                    end else if (mid)
                        s_seen = 1'b1;

                    early = mid && phase >= 6'd24 && phase < 6'd44;
                    late  = mid && phase > 6'd4 && phase < 6'd24;
                    advance = phase + (early ? 6'd6 : late ? 6'd4 : 6'd5);
                    // The largest sum is 53. Subtracting 48 changes
                    // just the two high bits, which both become zero.
                    {high_bits, s_q} = {advance[5:4] == 2'b11 ? 2'b00 : advance[5:4],
                                        advance[3:0]};
                end else if (fast) begin
                    mid = edg && age >= 4'd7 && age <= 4'd12;
                    if (!mid && age >= 4'd12)
                        s_st = IDLE;
                    {s_seen, s_q} = mid ? 4'd1 : age + 4'd1;
                end else begin
                    if (s_q == 3'd3) begin
                        if (!s_seen)
                            s_st = IDLE;
                        s_seen = 1'b0;
                    end
                    if (mid)
                        s_seen = 1'b1;
                    s_q = s_q + ((mid && s_q == 3'd2) ? 3'd0 : (mid && s_q == 3'd7) ? 3'd2 : 3'd1);
                end
                if (mid) begin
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
            end
            sample = {high_bits, start, got, x, s_st, s_q, s_seen, s_alt, s_last};
        end
    endfunction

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
    // At 40 MHz q counts the samples of a bit. The middle edge of each Manchester
    // bit belongs at q = 0 or 1. An edge there or one sample to either side
    // (q = 7, 2), is that edge and gives the bit: the level after it. One sample
    // to either side also moves q by one towards the edge; that is how the
    // receiver follows the sender's clock. An edge anywhere else is the edge
    // between two bits. A bit with no edge in its middle is the end of the frame.
    // A frame starts with a 1 after a 1 that follow six or more alternating bits
    // (the preamble is 62 of them).
    //
    // At 48 MHz a bit lasts 9.6 samples. In mode 1 {seen, q} counts half
    // clocks from the last midpoint. An edge after only four or five samples
    // is between bits. Take an edge seven to twelve samples later as the next
    // midpoint. Each accepted edge starts a fresh count.
    //
    // Mode 2 follows a slower change in timing. Each half clock advances
    // the phase by five units out of 48. Accept one edge per window around
    // zero. A displaced edge moves that window by only one unit.
    wire        fast_window = (SUPPORT_48 != 0) && rate48[0];
    wire        tracking = (SUPPORT_48 != 0) && rate48[1];
    wire [2:0]  first_hi, next_hi;
    wire [12:0] a, b;
    assign {first_hi, a} = sample({prev, st, q, seen, alt, last}, line_s,
                                 fast_window, tracking, phase_hi);
    assign {next_hi, b} = sample(a[10:0], n1, fast_window, tracking, first_hi);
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
            phase_hi <= 3'd0;
            n1 <= 1'b0;  prev <= 1'b0;  st <= IDLE;  q <= 3'd0;  seen <= 1'b0;
            alt <= 3'd0;  last <= 1'b0;  valid <= 1'b0;  bit_o <= 1'b0;
        end else begin
            n1 <= n0;
            phase_hi <= next_hi;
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
