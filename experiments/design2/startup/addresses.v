`default_nettype none
// The FIFO may pause before any word. The host may pause between any
// two operations. Choose a fresh frame length and policy at every arm.
module addresses(input clk, next_op, core_busy, no_word, guard,
                 input [13:0] length, input [31:0] head, input [15:0] stray);
    `include "mimic_regs.vh"
    `include "streams.vh"

    localparam ARM=0, POLL=1, STOP=2, POINTER=3, DATA=4, DONE=5;
    reg live=0, gap=0, extra=0;
    reg [2:0] phase=ARM;
    reg [13:0] bits=0;
    reg [9:0] accepted=0, written=0, asked=0;
    wire [9:0] total = bits[13:4] + 2 + extra;
    wire [9:0] limit = extra ? GUARDED[25:16] : SAVED[25:16];
`ifdef READ_FLAG
    wire [9:0] want = total;
`else
    wire [9:0] want = extra ? total - 1 : bits[13:4] + bits[3];
`endif
    wire [31:0] reply;
    wire step = live && next_op && !gap && phase != DONE;
    wire launch = step && phase == ARM && length <= MAX_BITS;
    wire poll = step && phase == POLL;
    wire stop = step && phase == STOP;
    wire point = step && phase == POINTER;
    wire get = step && phase == DATA;
    wire other = live && !step && core_busy;
    wire [6:0] regno = other ? A_CTRL : point ? A_STORE_PTR : get ? A_STORE_DATA : A_STREAM_RX;
    wire [31:0] command = launch ? (guard ? GUARDED : SAVED) : 0;
    wire empty = no_word || accepted == total || phase != POLL;

    // Check one arbitrary word all the way from the queue to the host.
    // One synchronous memory clock. Other data may be anything.
    (* anyconst *) reg [9:0] chosen;
    reg [15:0] expected, cell_data;
    reg returning=0;
    wire [15:0] response = returning ? cell_data : stray;
    wire [9:0] addr, ptr, position, end_at;
    wire [15:0] data, pending, ahead;
    wire [6:0] core;
    wire [3:0] pages;
    wire [1:0] source;
    wire core_read, active, rd, wr, lookup, bytes, poke, write_at;
    wire have, page_busy, sending, refill;
    wire pop = core_read && core == A_SM_BASE + A_SM_RXF;
    mimic_store store(
        .clk(clk), .rst_n(live), .h_addr(regno),
        .h_we(launch || stop || point), .h_re(poll || get || other),
        .h_wdata(command), .h_rdata(reply), .c_re(core_read), .c_addr(core),
        .c_rdata(32'd0), .seq_idle(1'b1), .seq_setup(1'b0), .seq_target(1'b0),
        .seq_addr(7'd0), .seq_data(32'd0), .tx_full(4'd0), .rx_top(4'd1),
        .rx_empty({3'b111, empty}), .rx_head({96'd0, head}), .sm_enable(4'd1),
        .page_val(20'd0), .page_mask(20'd0), .m_dout(response), .m_ren(rd), .m_wen(wr),
        .m_addr(addr), .m_din(data), .ptr(ptr), .ahead(ahead), .pg_busy(page_busy), .pend(pages),
        .tx_run(sending), .refill(refill), .rx_run(active), .rx_addr(position),
        .rx_end(end_at), .rx_sm(source), .rx_wr(write_at), .rx_look(lookup),
        .rx_bytes(bytes), .rx_poke(poke), .rx_have(have), .rx_word(pending));

    reg seen=0, prior;
    reg [15:0] previous;
    always @(posedge clk) begin
        live <= 1;
        if (live) begin
            if (launch) begin
                extra <= guard;
                bits <= length;
                asked <= 0;
                accepted <= 0;
                written <= 0;
                phase <= POLL;
            end
            if (poll && reply[9:0] >= total) phase <= STOP;
            if (stop) phase <= POINTER;
            if (point) phase <= want == 0 ? DONE : DATA;
            if (get) begin
                asked <= asked + 1;
                if (asked + 1 == want) phase <= DONE;
                if (asked == chosen) begin
                    assert(reply == {16'd0, expected});
                    cover(seen && prior != extra && previous != expected);
                    prior <= extra;
                    previous <= expected;
                    seen <= 1;
                end
            end
            if (phase == DONE && !gap) phase <= ARM;
`ifdef TOO_FAST
            gap <= 0;
`else
            gap <= point || get;
`endif
            if (pop) begin
                assert(!empty);
                if (accepted == chosen) expected <= head[31:16];
                accepted <= accepted + 1;
            end
            if (wr) begin
                assert(phase == POLL && addr == written && !rd);
                if (addr == chosen) begin
                    assert(data == expected);
                    cell_data <= data;
                end
                written <= written + 1;
            end
            returning <= rd && addr == chosen;
            if (rd) assert(addr < written);

`ifndef CONTROL
            // Facts needed to induct across stalls and subsequent frames.
            assert(phase <= DONE && bits <= MAX_BITS && total <= limit);
            assert(!pages && !page_busy && !sending && !source);
            assert(!lookup && !bytes && !poke && !write_at);
            assert(written <= accepted && accepted <= total);
            assert(accepted == written + have && (!have || phase == POLL));
            if (chosen < written) assert(cell_data == expected);
            if (chosen == written && have) assert(pending == expected);
            if (phase == POLL || phase == STOP) begin
                assert(position == written && end_at == limit);
                assert(active == (written != limit));
                if (poll) assert(reply == {active, 5'd0, limit, 6'd0, written});
            end else begin
                assert(!position && !active && !end_at);
            end
            if (phase >= STOP) assert(written == total);
            if (phase == ARM) assert(!refill);
            if (refill) assert(ptr < written);
            if (phase == DATA || phase == DONE) begin
                assert(ptr == asked && refill == gap);
                if (!gap && ptr == chosen) assert(ahead == expected);
                assert(asked <= want && (phase == DONE) == (asked == want));
            end else begin
                assert(!gap);
                if (phase != ARM) assert(!asked);
            end
`endif
        end
    end
endmodule
