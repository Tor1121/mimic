// SPDX-License-Identifier: Apache-2.0
// The SPI port's spike filter switched on or off at any moment, also in the
// middle of a transfer (SYSCFG.HOSTFILT_OFF). spi_props.vh keeps the setting
// still. This is the port's own filter for one wire (mimic_spi.v, sck_now and
// csn_now; the first line of code below must be the same) with the setting
// free in every clock. The wire has no spikes here and holds each level for
// at least one clock.
//
// Proven: the level the port goes by is the wire's of two or of three clocks
// ago, and once a change has been seen it is not unseen. So every edge of the
// wire is seen once, never twice and never not.
`default_nettype none
module filter_switch (input wire clk, wire_in, filter);
    reg  [2:0] s = 3'b000;
    reg        f = 1'b0;
`ifdef WRONG
    wire now = (!filter || s[2] == s[1]) ? s[0] : f;     // one sample too early: must fail
`else
    wire now = (!filter || s[2] == s[1]) ? s[1] : f;
`endif
    reg  [3:0] past = 4'b0000;          // the wire as it was 1 to 4 clocks ago
    reg  [2:0] t = 3'd0;
    always @(posedge clk) begin
        s <= {s[1:0], wire_in};
        f <= now;
        past <= {past[2:0], wire_in};
        if (t != 3'd7) t <= t + 3'd1;
    end
    always @* begin
        if (t < 3'd4) assume (!wire_in);
        if (t >= 3'd4) begin
            assert (s == past[2:0]);
            assert (now == past[1] || now == past[2]);
            assert (f == past[2] || f == past[3]);
            if (f == past[1]) assert (now == f);
        end
    end
endmodule
