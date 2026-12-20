`default_nettype none
// Rate of the two store streams with and without host status reads.
// The receiver can offer three words in sixteen clocks. The transmitter
// can stop accepting data at any time.
module drain(input clk, input [9:0] count, input full, input arrival, input go, input read);
    `include "mimic_regs.vh"
    reg [1:0] phase = 0;
    wire begin_rx = phase == 1;
    wire begin_tx = phase == 2;
    wire live = phase == 3;
    wire [9:0] words = count < 36 || count > 763 ? 10'd763 : count;
    wire [9:0] start = -words;
    wire [6:0] address;
    wire write, fetch;
    wire put = write && address == {3'd5, A_SM_TXF};
    wire take = fetch && address == {3'd2, A_SM_RXF};
    wire tx_run, tx_have, rx_run, rx_have, read_tx, store_write;
    wire page, queued, lookup, answer, poke, wide, random_write;
    wire [3:0] pend;
    wire [1:0] tx_id, rx_id;
    wire [9:0] next, limit, dest, rx_limit, location;
    reg [9:0] accepted = 0;
    reg [3:0] level = 0;
    reg [14:0] recent = 0;
    reg [4:0] events;
    integer i;
    always @* begin
        events = 0;
        for (i = 0; i < 15; i = i+1)
            events = events + recent[i];
    end
    reg started = 0;
    // One write can start both machines after any amount of prefill.
    wire trigger = live && !started && go;
    wire push = started && arrival && events < 3 && accepted < 761;
    // Allow either no status reads or one read in any four clocks.
    reg [2:0] reads = 0;
`ifdef SPARSE
    localparam SLOTS = 3, RX_DELAY = 4, TX_DELAY = 5;
    wire poll = live && started && read && !reads;
`else
    localparam SLOTS = 2, RX_DELAY = 2, TX_DELAY = 4;
`ifdef BUSY
    wire poll = live && started;
`else
    wire poll = 0;
`endif
`endif
    mimic_store store(
        .clk(clk), .rst_n(phase != 0),
        .h_addr(begin_rx ? A_STREAM_RX : begin_tx ? A_STREAM_TX : trigger ? A_IRQ_FORCE : A_IRQ),
        .h_we(begin_rx || begin_tx || trigger), .h_re(poll),
        .h_wdata(begin_rx ? {1'b1, 5'd0, 10'd761, 16'd0} : trigger ? 32'h30 :
                            {1'b1, 1'b0, 2'd3, 18'd0, start}),
        .c_addr(address), .c_we(write), .c_re(fetch), .c_rdata(32'd0),
        .seq_idle(1'b1), .seq_target(1'b0), .seq_setup(1'b0),
        .seq_addr(7'd0), .seq_data(32'd0),
        .tx_full({full, 3'd0}), .rx_empty({3'b111, level == 0}), .rx_top(4'd1),
        .rx_head(128'd0), .sm_enable(4'd11), .page_val(20'd0), .page_mask(20'd0),
        .tx_run(tx_run), .tx_have(tx_have), .tx_sm(tx_id), .tx_wide(wide),
        .m_wen(store_write), .f_tx(read_tx), .m_addr(location),
        .rx_addr(dest), .rx_end(rx_limit), .rx_run(rx_run), .rx_have(rx_have),
        .tx_addr(next), .tx_end(limit), .pg_busy(page), .pend(pend), .wait_q(queued),
        .rx_look(lookup), .rx_sm(rx_id), .ans_have(answer), .rx_poke(poke), .rx_wr(random_write)
    );

    reg [9:0] written = 0, requested;
    reg [9:0] left;
    reg [3:0] wait_tx = 0, wait_rx = 0;
    wire [9:0] remaining = -next;
    always @(posedge clk) begin
        reads <= {reads[1:0], poll};
        if (!live) phase <= phase + 1;
        if (begin_tx) begin
            left <= words;
            requested <= start;
        end
        if (phase != 0) begin
            assert(!wide && !page && !pend && !queued && !lookup && !answer && !poke && !random_write);
            assert(rx_id == 0 && limit == 0);
            if (!live) assert(level == 0 && !accepted && !tx_run && !tx_have && !rx_have);
        end
        if (live) begin
            if (trigger) started <= 1;
            if (!started) assert(!accepted && !recent && !level && !rx_have);
            if (read_tx) requested <= requested + 1;
            if (store_write) written <= written + 1;
            assert(next == requested && dest == written);
            recent <= {recent[13:0], push};
            if (take && !push) level <= level - 1;
            if (push && !take) level <= level + 1;
            if (push) accepted <= accepted + 1;
            if (put) left <= left - 1;
            assert(accepted <= 761 && level <= SLOTS);
            assert({1'b0, accepted} == {1'b0, dest} + rx_have + level);
            assert(rx_limit == 761 && rx_run == (dest != 761));
            assert(!rx_have || rx_run);
            if (take) assert(level != 0);
            if (store_write) assert(!read_tx && location == dest && rx_have);
            if (read_tx) assert(location == next && next >= 261 && left > 0);
            assert(tx_id == 3 && tx_run == (next != 0));
            assert(left <= 763 && {1'b0, left} == {1'b0, remaining} + tx_have);
            if (put) assert(!full && left != 0 && tx_have);
            if (left != 0 && !full && !put) begin
                assert(wait_tx < TX_DELAY);
                wait_tx <= wait_tx + 1;
            end else wait_tx <= 0;
            if (level != 0 && !take) begin
                assert(wait_rx < RX_DELAY);
                wait_rx <= wait_rx + 1;
            end else wait_rx <= 0;
            cover(wait_rx == RX_DELAY && take && put == 0);
            cover(level == SLOTS && take);
            cover(wait_tx == TX_DELAY && put);
        end
    end
endmodule
