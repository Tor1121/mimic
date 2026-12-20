`default_nettype none

// Observe the existing memory controller from its host and queue interfaces.
// Each read from memory may return any word one clock later.
module data(input clk, input advance, input [9:0] length,
            input [15:0] outgoing, input [15:0] response,
            input [31:0] incoming, input full, input empty,
            input status, input [1:0] which);
    `include "mimic_regs.vh"
    localparam RESET = 0, SEEK = 1, LOAD = 2, HEADER = 3;
    localparam RX = 4, TX = 5, READY = 6, ACTIVE = 7;
    localparam [6:0] TXF = {3'd5, A_SM_TXF}, RXF = {3'd2, A_SM_RXF};
    reg [2:0] phase = RESET;
    // Exactly the end of memory is used. A start of 261 leaves 763 words.
    wire [9:0] total = length >= 36 && length <= 763 ? length : 10'd36;
    reg [9:0] first = 0, pointer = 0;
    wire select = phase == SEEK && advance;
    wire preload = phase == LOAD && advance;
    wire header = phase == HEADER && advance;
    wire setup_rx = phase == RX && advance;
    wire setup_tx = phase == TX && advance;
    wire trigger = phase == READY && advance;
    wire poll = phase == ACTIVE && status;
    wire [6:0] host_address =
        select ? A_STORE_PTR : preload ? A_STORE_DATA : header ? TXF :
        setup_rx ? A_STREAM_RX : setup_tx ? A_STREAM_TX : trigger ? A_IRQ_FORCE :
        which == 0 ? {3'd2, A_SM_ADDR} : which == 1 ? {3'd5, A_SM_ADDR} : A_IRQ;
    wire [31:0] host_data =
        select ? {22'd0, -total} : setup_rx ? {1'b1, 5'd0, 10'd761, 16'd0} :
        setup_tx ? {1'b1, 1'b0, 2'd3, 18'd0, first} : trigger ? 32'h30 : {16'd0, outgoing};

    wire tx_run, tx_have, rx_run, rx_have, wide, page, waiting, lookup, answer, poke;
    wire [3:0] pend;
    wire [1:0] tx_id, rx_id;
    wire [9:0] tx_addr, rx_addr, tx_end, rx_end, ptr;
    wire random_write;
    wire [15:0] tx_word, rx_word;
    wire read_mem, write_mem, read_tx, refill;
    wire [15:0] memory_in;
    wire [9:0] location;
    wire [6:0] address;
    wire [31:0] wdata;
    wire write, fetch;
`ifdef WRONG_HALF
    localparam [3:0] TOP = 0;
`else
    localparam [3:0] TOP = 1;
`endif
    mimic_store store(
        .clk(clk), .rst_n(phase != RESET),
        .h_addr(host_address), .h_wdata(host_data), .h_re(poll),
        .h_we(select || preload || header || setup_rx || setup_tx || trigger),
        .c_addr(address), .c_we(write), .c_re(fetch), .c_rdata(32'd0), .c_wdata(wdata),
        .seq_idle(1'b1), .seq_target(1'b0), .seq_setup(1'b0), .seq_addr(7'd0), .seq_data(32'd0),
        .tx_full({full, 3'd0}), .rx_empty({3'b111, phase != ACTIVE || empty}), .rx_top(TOP),
        .rx_head({96'd0, incoming}), .sm_enable(4'd11), .page_val(20'd0), .page_mask(20'd0),
        .m_dout(response), .m_wen(write_mem), .m_ren(read_mem), .m_addr(location), .m_din(memory_in),
        .rx_wr(random_write), .tx_word(tx_word), .rx_word(rx_word),
        .f_tx(read_tx), .ptr(ptr), .refill(refill),
        .tx_addr(tx_addr), .rx_addr(rx_addr), .tx_end(tx_end), .rx_end(rx_end),
        .tx_sm(tx_id), .rx_sm(rx_id), .pg_busy(page), .pend(pend), .wait_q(waiting),
        .rx_look(lookup), .rx_poke(poke), .ans_have(answer), .tx_wide(wide),
        .tx_run(tx_run), .tx_have(tx_have), .rx_run(rx_run), .rx_have(rx_have));

    // One entry may be waiting in each direction. Compare where it goes
    // and exactly which bits it contains. No stability assumption on the
    // RAM response, the next receive word, or either queue status.
    reg [9:0] source = 0, destination = 0;
    reg refreshed = 0;
    reg pending = 0, fresh = 0, buffered = 0, ahead = 0;
    reg [15:0] saved, received;
    wire give = pending && !full && !poll && !trigger;
    wire drain = buffered && !ahead;
    wire take = phase == ACTIVE && !poll && !give && !empty &&
                destination < 761 && (!buffered || (drain && destination < 760));
    wire read_word = phase >= READY && source != 0 && !pending && !ahead && !buffered;
    // The first RX write, to word zero, also makes the host fetch
    // that address again. The reply is valid but belongs to the host.
`ifdef WRONG_SAMPLE
    wire [15:0] expected = (fresh || refreshed) ? response : saved;
`else
    wire [15:0] expected = fresh ? response : saved;
`endif

    always @(posedge clk) begin
        if (phase == RESET) phase <= SEEK;
        else begin
            if (advance && phase != ACTIVE && (phase != LOAD || pointer == 1023))
                phase <= phase + 1;
            if (select) begin
                pointer <= -total;
                first <= -total;
            end
            if (preload) pointer <= pointer + 1;
            ahead <= select || preload || (drain && destination == pointer);
            if (setup_tx) source <= first;
            if (read_word) source <= source + 1;
            if (drain) destination <= destination + 1;
            buffered <= take || (buffered && !drain);
            if (take) received <= incoming[31:16];
            pending <= read_word || (pending && !give);
            fresh <= read_word;
            refreshed <= pending && !give && read_mem && !read_word;
            if (fresh) saved <= response;

            // Induction invariants, including the gap from loading to arming.
            assert(!random_write && !page && !pend && !waiting && !lookup && !answer && !poke && !wide);
            assert(!tx_end && !rx_id && ptr == pointer && ahead == refill);
            if (phase != LOAD) assert(!pointer);
            if (phase == LOAD) assert(pointer >= first);
            if (phase > SEEK) assert(first >= 261 && first <= 988);
            if (phase > HEADER) assert(!ahead || phase == ACTIVE);
            assert(source == tx_addr && tx_run == (source != 0));
            if (source != 0) assert(source >= first);
            assert(destination == rx_addr && destination <= 761);
            assert(tx_id == (phase >= READY ? 3 : 0));
            assert(rx_end == (phase >= TX ? 761 : 0));
            assert(rx_run == (phase >= TX && destination < 761));
            assert(pending == tx_have && buffered == rx_have);
            if (phase < READY) assert(!source && !pending);
            if (phase < ACTIVE) assert(!destination && !buffered);
            if (buffered) assert(destination < 761 && received == rx_word);
            if (fresh) assert(pending);
            if (pending) assert((fresh ? response : saved) == tx_word);

            // Check both buses, including read-ahead traffic for the host.
            assert(write_mem == (preload || drain));
            assert(read_mem == ((ahead && !preload) || read_word));
            assert(read_tx == read_word);
            assert(!(write_mem && read_mem));
            if (preload) assert(location == pointer && memory_in == outgoing);
            if (drain) assert(location == destination && memory_in == received);
            if (read_word) assert(location == source);
            if (read_mem && !read_word) assert(location == pointer);
            assert(write == (header || trigger || give));
            assert(fetch == (poll || take));
            if (header || trigger || poll) assert(address == host_address);
            if (header || trigger) assert(wdata == host_data);
            if (take) assert(address == RXF);
            if (give) assert(address == TXF && wdata == {expected, expected});

            if (refreshed) assert(pending && !fresh);
            cover(preload && pointer == 261);
            cover(give && refreshed && response != saved);
            cover(give && drain && wdata[15:0] != memory_in);
            cover(drain && take && received != incoming[31:16]);
            cover(phase == ACTIVE && ahead && poll && buffered);
        end
    end
endmodule
