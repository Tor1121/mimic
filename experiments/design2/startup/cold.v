`default_nettype none
// The program feeds zeros to machine 0's RX queue. The host may stall,
// poll, or use the core bus. No other store operations or page swaps.
module initialization(input clk, next_command, no_word, use_bus, input [15:0] stray);
    `include "mimic_regs.vh"
    `include "cold-words.vh"
    reg live = 0;
    reg [2:0] phase = 0;
    reg [10:0] writes = 0;
    reg refreshed = 0, read_pending = 0;
    wire [31:0] status;
    wire [9:0] position, stop;
    wire [1:0] source;
    wire active, lookup, bytes, poke, write_at;
    wire [15:0] data, ahead, page, tx, answer, pending;
    wire [9:0] addr, ptr;
    wire [2:0] last;
    wire [3:0] pend;
    wire rd, wr, have, page_busy, sending, refill;
`ifdef ALWAYS_READY
    // A concrete witness for the long path through both wrap points.
    wire step = live, empty = 0, other = 0;
`else
    wire step = live && next_command;
    wire empty = no_word, other = live && !step && use_bus;
`endif
    wire poll = phase == 1 || phase == 3;
    wire launch = step && !poll && phase != 5;
    wire [31:0] command = phase == 0 ? FIRST : phase == 2 ? SECOND : STOP;
`ifdef TOUCH_POINTER
    // Negative control. Even writing the pointer alone starts a read.
    wire [6:0] stream = phase == 0 ? A_STORE_PTR : A_STREAM_RX;
`else
    wire [6:0] stream = A_STREAM_RX;
`endif

    // Before the first read even the output of a good SRAM can be
    // arbitrary. The only legitimate read returns a just-written zero.
`ifdef BAD_RESPONSE
    wire [15:0] reply = stray;
`else
    wire [15:0] reply = read_pending ? 16'd0 : stray;
`endif
    mimic_store store(
        .clk(clk), .rst_n(live), .h_addr(other ? A_CTRL : stream),
        .h_we(launch || other), .h_re(step && poll), .h_wdata(command), .h_rdata(status),
        .c_rdata(32'd0), .seq_idle(1'b1), .seq_setup(1'b0), .seq_target(1'b0),
        .seq_addr(7'd0), .seq_data(32'd0), .tx_full(4'd0), .rx_top(4'd0),
        .rx_empty({3'b111, empty}), .rx_head(128'd0), .sm_enable(4'd1),
        .page_val(20'd0), .page_mask(20'd0), .m_dout(reply), .m_ren(rd), .m_wen(wr),
        .m_addr(addr), .m_din(data), .ahead_q(ahead), .pg_data_q(page),
        .tx_word_q(tx), .ans_q(answer), .ptr(ptr), .last_rd(last),
        .pg_busy(page_busy), .pend(pend), .tx_run(sending), .refill(refill),
        .rx_run(active), .rx_addr(position), .rx_end(stop), .rx_sm(source),
        .rx_wr(write_at), .rx_look(lookup), .rx_bytes(bytes), .rx_poke(poke),
        .rx_have(have), .rx_word(pending));

    always @(posedge clk) begin
        live <= 1;
        if (live) begin
            if (launch || (step && poll && !status[31])) phase <= phase + 1;
            if (wr) begin
                assert(writes < 1024 && addr == writes[9:0] && data == 0);
                writes <= writes + 1;
            end
            if (rd) begin
                assert(!wr && !refreshed && writes == 1 && addr == 0);
                refreshed <= 1;
            end
            read_pending <= rd;
            assert({ahead, page, tx, answer} == 0);
            if (phase == 5) begin
                assert(writes == 1024 && refreshed);
                cover(!wr && !rd && writes == 1024 && refreshed);
            end
`ifndef TOUCH_POINTER
            // These equalities make the word order inductive even if
            // the host stops in the middle of either stream forever.
            assert(phase <= 5 && ptr == 0 && !page_busy && !pend && !sending);
            assert(last == (read_pending ? 1 : 0));
            assert(refill == (writes == 1 && !refreshed));
            assert(refreshed == (writes != 0 && !refill));
            assert(!have || (poll && pending == 0));
            if (phase == 0) assert(writes == 0);
            if (phase == 1) assert(writes <= 512 && (writes < 512 || !have));
            if (phase == 2) assert(writes == 512);
            if (phase == 3) assert(writes >= 512 && writes <= 1024 && (writes < 1024 || !have));
            if (phase >= 4) assert(writes == 1024);
            assert(!lookup && !bytes && !poke && !write_at && source == 0);
            assert(position == writes[9:0]);
            assert(stop == (phase == 1 || phase == 2 ? 512 : 0));
            assert(active == (poll && position != stop));
            if (step && poll) assert(status == {active, 5'd0, stop, 6'd0, position});
`endif
        end
    end
endmodule
