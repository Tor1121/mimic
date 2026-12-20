`default_nettype none
// The bit count has already left the FIFO. The store is the only
// writer. The sender can take its first word just after the command.
module supply(input clk, input [9:0] count, input arrival, input go, input read, input want);
    reg [3:0] fill = 0;
    reg [2:0] guard = 0;
    wire full, empty;
    wire [3:0] level;
    wire begin_tx, live, trigger, started, put;
    wire [9:0] words, left;
    reg [9:0] remaining;
    wire take = started && remaining != 0 && want && guard == 0;
    drain traffic(.clk(clk), .count(count), .arrival(arrival), .go(go && fill == 12),
        .read(read), .full(full), .live(live), .trigger(trigger), .started(started),
        .begin_tx(begin_tx), .words(words), .put(put), .left(left));
    mimic_fifo buffer(.clk(clk), .rst_n(live), .flush(1'b0),
        .join_tx(1'b1), .join_rx(1'b0), .tx_pop(take), .tx_push(put), .tx_wdata(32'd0),
        .tx_full(full), .tx_empty(empty), .tx_level(level),
        .rx_push(1'b0), .rx_pop(1'b0), .rx_wdata(32'd0));

    always @(posedge clk) begin
        if (begin_tx) remaining <= words;
        if (live) begin
            if (fill < 12) fill <= fill + 1;
            if (take) begin
                remaining <= remaining - 1;
`ifdef FAST
                guard <= 0;
`else
                // Allow the next word seven clocks later. The real
                // program waits at least 76 clocks.
                guard <= 6;
`endif
            end else if (guard != 0) guard <= guard - 1;
            assert(level <= 8 && remaining <= 763);
            assert(remaining == {1'b0,left} + level);
            assert(!started || fill == 12);
            if (!started) assert(remaining >= 36 && guard == 0);
            if (trigger) assert(level >= 2);
            if (started) begin
                assert(empty == (remaining == 0));
                if (guard == 0 && remaining >= 2) assert(level >= 2);
                if (take) assert(!empty);
            end
            cover(take && level == 8);
            cover(put && started && level == 7);
        end
    end
endmodule
