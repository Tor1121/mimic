// SPDX-License-Identifier: Apache-2.0
// Inductive cut just before a possible sample. Other machines can issue
// arbitrary requests. No assumption about memory port availability.
module drain(input clk, input [1:0] action, input [31:0] payload,
             input [19:0] page_mask, page_val, input [15:0] m_dout);
    localparam START = 0, GAP = 1, PUSH = 2;
    reg [2:0] step = 0;
    reg [1:0] kind;
    wire first = step==0;
    wire [1:0] op = first ? action : kind;
    wire start = first && op==START;
    wire push = first && op==PUSH;

    wire we, re, setup, go, seq_target;
    wire [6:0] addr, sw_addr;
    wire [31:0] bus, sw_data;
    assign seq_target = addr==7'h10;
    mimic_seq seq (.clk(clk), .rst_n(1'b1), .req(we && seq_target),
        .req_imem(seq_target), .req_addr(addr), .req_data(bus),
        .imem_ptr(5'b0), .imem_mask(4'b0), .sw_setup(setup), .sw_go(go),
        .sw_addr(sw_addr), .sw_data(sw_data));

    // Host pop path from mimic_core. Joined queues and neighbour links
    // are disabled in the two recorder programs.
    wire pop = re && addr==7'h57;
    wire [31:0] head;
    wire empty, full;
    wire [3:0] fill;
    wire [2:0] wr, rd;
    mimic_fifo fifo (.clk(clk), .rst_n(1'b1), .flush(1'b0),
        .join_tx(1'b0), .join_rx(1'b0), .tx_push(1'b0), .tx_pop(1'b0),
        .tx_wdata(32'd0), .rx_push(push), .rx_wdata(payload),
        .rx_pop(pop), .rx_rdata(head), .rx_empty(empty), .rx_full(full),
        .rx_level(fill), .rx_wr(wr), .rx_rd(rd));

    wire [9:0] m_addr, rx_addr, rx_end, ptr;
    wire [15:0] m_din, rx_word;
    wire [1:0] rx_sm;
    wire [5:0] word;
    wire m_wen, m_ren, f_page, refill, busy, have, jump, wait_q, fair;
    wire rx_have, rx_run, rx_look, rx_poke, rx_wr, tx_run, tx_have, ans_have;
    mimic_store store (.clk(clk), .rst_n(1'b1), .m_dout(m_dout),
        .h_addr(7'h1f), .h_we(start), .h_re(1'b0), .h_wdata(32'hb2000020),
        .c_addr(addr), .c_we(we), .c_re(re), .c_wdata(bus), .c_rdata(32'b0),
        .seq_idle(!setup && !go), .seq_target(seq_target), .seq_setup(setup),
        .seq_addr(sw_addr), .seq_data(sw_data),
        .tx_full(4'b0), .rx_empty({empty,3'b111}),
        .rx_top(`RX_TOP), .rx_head({head,96'b0}), .sm_enable(4'hf),
        .page_mask(page_mask), .page_val(page_val),
        .m_addr(m_addr), .m_din(m_din), .m_ren(m_ren), .m_wen(m_wen),
        .f_page(f_page), .refill(refill), .ptr(ptr), .pg_busy(busy),
        .pg_have(have), .pg_jump(jump), .pg_word(word), .wait_q(wait_q),
        .fair_pages(fair), .rx_have(rx_have), .rx_run(rx_run), .rx_addr(rx_addr),
        .rx_end(rx_end), .rx_sm(rx_sm), .rx_word(rx_word), .rx_look(rx_look),
        .rx_poke(rx_poke), .rx_wr(rx_wr), .tx_run(tx_run), .tx_have(tx_have),
        .ans_have(ans_have));

    // At a sampling boundary the last word may still be in the store's
    // input register. In this case no refill can be owed. A competing
    // fetch can delay its write by exactly one further edge.
    wire page_ok = !(setup && go) && word<=32 && (!have || (busy && word<32))
                   && (!jump || (busy && word==32 && !have));
    wire configured = rx_sm==3 && rx_end==512 && !rx_look && !rx_poke && !rx_wr
                   && rx_addr>=32 && rx_addr<=512 && rx_run==(rx_addr<512);
    wire quiet = page_ok && !wait_q && !tx_run && !tx_have && !ans_have;
    wire ready = quiet && configured && empty && wr==rd && !wr[2]
                   && (!rx_have || (rx_run && !refill));
    wire [9:0] next_slot = rx_addr+rx_have;
    reg [9:0] dest, address;
    reg [31:0] sample;
    reg previous, popped;
    reg [15:0] older;
    always @(posedge clk) begin
        step <= step+1;
        address <= start ? 10'd32 : (rx_addr+m_wen);
        if (first) begin
            kind <= action;
            dest <= next_slot;
            sample <= payload;
            older <= rx_word;
            previous <= rx_have && !m_wen;
            popped <= 0;
        end else begin
            previous <= 0;
            if (pop) popped <= 1;
        end
    end

    always @* begin
        if (first) begin
            assume(action<=PUSH);
            if (start) begin
                assume(quiet && !rx_run && !rx_have);
                assume(empty && wr==rd && !wr[2]);
            end else begin
                assume(ready);
                if (push) assume(next_slot<512);
            end
            assert(!pop && !full);
            assert(!m_wen || (rx_have && m_addr==rx_addr && m_din==rx_word));
            assert(!rx_have || m_wen || f_page);
        end else begin
            assert(quiet && configured && !full);
            assert(rx_addr==address);
            assert(!previous || (m_wen && m_addr+1==dest && m_din==older));
            if (op==START) begin
                assert(ready && next_slot==32 && !rx_have && !m_wen);
            end else begin
                assert(fill==((op==PUSH && !popped) ? 1 : 0));
                assert(!pop || (!empty && head==sample));
                assert(empty || head==sample);
                assert(next_slot==dest+popped);
                assert(!m_wen || (rx_have && !m_ren && m_addr==rx_addr && m_din==rx_word));
                if (!previous && rx_have) begin
                    assert(popped && rx_word==sample[15:0] && rx_addr==dest);
                end
                if (previous) assert(rx_have && !popped);
                if (op==GAP || step>=3) assert(ready);
                if (op==PUSH && step==3) assert(popped);
            end
        end
    end
endmodule
