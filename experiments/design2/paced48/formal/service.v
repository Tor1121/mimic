`default_nettype none
// Check one use of the two memory streams in the 48 MHz sender.
// Start with up to eight words waiting in the joined receive queue,
// then at most three new words in any sixteen clocks (data, tail, CRC).
module service(input clk, input command, input [9:0] count, input listen,
               input read, input full, input arrival, input [3:0] backlog);
    `include "mimic_regs.vh"

    reg [1:0] phase = 0;
    reg [2:0] reads = 0;
    wire begin_rx = phase == 1;
    wire begin_tx = phase == 2 && command;
    wire live = phase == 3;
    wire busy, held, wide, page, queued, lookup, answer, poke;
    wire [3:0] pend;
    wire [1:0] tx_id, rx_id;
    wire [9:0] next, limit;
    reg receiving;
    wire [9:0] ceiling = receiving ? 10'd263 : 10'd763;
    `ifdef OVERLAP
        wire [9:0] words = 264;
    `elsif FLOOD
        wire [9:0] words = 263;
    `else
        // All possible packet sizes, in words, including the preamble and FCS.
        wire [9:0] words = count < 36 || count > ceiling ? ceiling : count;
    `endif
    wire [9:0] start = -words;
    wire [9:0] location, destination, rx_limit;
    wire store_write, read_tx, rx_busy, rx_held;
    wire [6:0] address;
    wire write, fetch;
    wire put = write && address == {3'd5, A_SM_TXF};
    wire take = fetch && address == {3'd2, A_SM_RXF};

    // Ordinary status reads may occupy any two clocks out of four.
    wire poll = live && read && (reads == 0 || reads == 1 || reads == 2 || reads == 4);
    reg [3:0] level = 0;
    reg [14:0] recent = 0;
    reg [3:0] events;
    integer i;
    always @* begin
        events = 0;
        for (i = 0; i < 15; i = i+1)
            events = events + recent[i];
    end
    `ifdef FLOOD
        wire push = 1;
    `else
        wire push = arrival && events < 3 && (level < 8 || take);
    `endif
    wire [3:0] empty = {3'b111, (level == 0)};
    mimic_store store(
        .clk(clk), .rst_n(phase != 0),
        .h_addr(begin_rx ? A_STREAM_RX : begin_tx ? A_STREAM_TX : A_IRQ),
        .h_we(begin_rx || begin_tx), .h_re(poll),
        .h_wdata(begin_rx ? {listen, 5'd0, 10'd761, 16'd0} :
                            {1'b1, 1'b0, 2'd3, 18'd0, start}),
        .c_addr(address), .c_we(write), .c_re(fetch), .c_rdata(32'd0),
        .seq_idle(1'b1), .seq_target(1'b0), .seq_setup(1'b0),
        .seq_addr(7'd0), .seq_data(32'd0),
        .tx_full({full, 3'd0}), .rx_empty(empty), .rx_top(4'd0),
        .rx_head(128'd0), .sm_enable(4'd11), .page_val(20'd0), .page_mask(20'd0),
        .tx_run(busy), .tx_have(held), .tx_sm(tx_id), .tx_wide(wide),
        .m_wen(store_write), .f_tx(read_tx), .m_addr(location),
        .rx_addr(destination), .rx_end(rx_limit), .rx_run(rx_busy), .rx_have(rx_held),
        .tx_addr(next), .tx_end(limit), .pg_busy(page), .pend(pend), .wait_q(queued),
        .rx_look(lookup), .rx_sm(rx_id), .ans_have(answer), .rx_poke(poke)
    );

    // Count clocks only while unserved words and queue space coexist.
    // Include the clock of the transfer in the sixteen-clock bound.
    reg [3:0] age = 0;
    reg [9:0] left;
    wire [9:0] unrequested = -next;
    always @(posedge clk) begin
        if (phase < 2 || begin_tx) phase <= phase + 1;
        if (begin_rx) receiving <= listen;
        if (begin_rx) level <= (backlog <= 8) ? backlog : 8;
        if (phase >= 2) begin
            recent <= {recent[13:0], push};
            if (take && !push) level <= level - 1;
            if (push && !take && level != 8) level <= level + 1;
        end
        reads <= {reads[1:0],poll};

        if (begin_tx) left <= words;
        else if (live && put) left <= left - 1;
        if (phase != 0) begin
            assert(!wide && !page && !pend && !queued && !lookup && !answer && !poke);
            assert(rx_id == 0 && limit == 0);
            assert(level <= 8 && (!take || level != 0));
            if (!live) assert(!held && !busy && next == 0);
        end
        if (phase >= 2) begin
            assert(rx_limit == 761);
            assert(!rx_held || rx_busy);
            assert(!rx_busy || (receiving && destination < 761));
            if (store_write) assert(receiving && location < 761 && !read_tx);
        end
        if (live) begin
            // A stalled stream also keeps its address inside its buffer.
            assert(left <= ceiling);
            if (read_tx) assert(location >= (receiving ? 761 : 261));
            assert(tx_id == 3 && busy == (next != 0));
            assert({1'b0, left} == {1'b0, unrequested} + held);
            assert(!put || (!full && left != 0));
        end
        if (live && left != 0 && !full && !put) begin
            assert(age < 15);
            age <= age + 1;
        end else age <= 0;
        cover(live && receiving && age == 15 && put && left == 263);
    end
endmodule
