// SPDX-License-Identifier: Apache-2.0
// Start after host setup has drained. Stream requests and page writes
// remain arbitrary. The only sequenced engine write is IMEM_DATA.
module progress(input clk, input [15:0] m_dout, input [19:0] page_mask, page_val,
                input [3:0] tx_full, rx_empty, rx_top, sm_enable, input [127:0] rx_head);
    wire [6:0] addr, sw_addr;
    wire [31:0] data, sw_data;
    wire [3:0] hold, pend, pages_en;
    wire [1:0] owner;
    wire [5:0] word;
    wire we, setup, go, busy, have, jump, wait_q, refill, fair_pages;
    wire idle = !setup && !go;
    wire load = we && addr == 16;
    mimic_seq seq(.clk(clk), .rst_n(1'b1), .req(load), .req_imem(load),
        .req_addr(addr), .req_data(data), .imem_ptr(5'b0), .imem_mask(4'b0),
        .sw_setup(setup), .sw_go(go), .sw_addr(sw_addr), .sw_data(sw_data));
    mimic_store store(.m_dout(m_dout), .clk(clk), .rst_n(1'b1),
        .h_addr(7'b0), .h_we(1'b0), .h_re(1'b0), .h_hold(1'b0), .h_got(1'b1), .h_wdata(32'b0),
        .c_addr(addr), .c_we(we), .c_wdata(data), .c_rdata(32'b0),
        .seq_idle(idle), .seq_target(load), .seq_setup(setup),
        .seq_addr(sw_addr), .seq_data(sw_data), .tx_full(tx_full), .rx_empty(rx_empty),
        .rx_top(rx_top), .rx_head(rx_head), .sm_enable(sm_enable),
        .page_mask(page_mask), .page_val(page_val), .hold(hold), .pages_en(pages_en),
        .pg_busy(busy), .pg_have(have), .pg_jump(jump), .pg_sm(owner),
        .pg_word(word), .pend(pend), .wait_q(wait_q), .refill(refill), .fair_pages(fair_pages));

    wire [3:0] serving = busy ? 4'b1 << owner : 0;
    wire legal = !wait_q && !(setup && go) &&
        hold == (pend | serving) && !(|(pend & serving)) &&
        (busy ? (word <= 32 && (idle || word > 0) &&
                 (!jump || (word == 32 && idle)) &&
                 (!have || (word < 32 && !setup)) &&
                 (word == 0 || word == 32 || setup || have || (go && !refill)))
              : (idle && !jump && !have && !hold));

    // First memory read, then 32 writes three clocks apart, followed
    // by the force and its execution. Count down even during setup/go.
    // A stream write at the host pointer can trigger one read-ahead
    // before the first fetch. Later read-aheads fit into setup/go.
    wire [8:0] left = jump ? 1 : word == 0 && !have ? 99 + refill :
                      98 - 3*word + (setup ? 2 : go ? 1 : 0);
    // Fixed priority retains the two original bounds. In rotating mode
    // count the maximum number of loads until our turn, modulo four.
    wire [1:0] dist0 = 2'd0 - owner;
    wire [1:0] dist1 = 2'd1 - owner;
    wire [8:0] rank0 = !hold[0] ? 0 : left + (fair_pages ? 100*dist0 : owner == 0 ? 0 : 100);
    wire [8:0] rank1 = !hold[1] ? 0 : left + (fair_pages ? 100*dist1 : owner == 1 ? 0 : owner == 0 ? 100 : 200);
    reg second = 0;
    reg [8:0] last0, last1;
    reg [3:0] requested;
    integer i;
    always @(posedge clk) begin
        second <= 1;
        last0 <= rank0;
        last1 <= rank1;
        for (i=0; i<4; i=i+1)
            requested[i] <= !hold[i] && pages_en[i] && |page_mask[5*i +: 5];
    end
    always @* begin
        if (!second) begin
            assume (legal);
            assert (!we || addr == 16 || (addr >= 32 && addr < 96 &&
                    (addr[3:0] == 4 || addr[3:0] == 6)));
            if (fair_pages)
                assert (rank0 <= 400 && rank1 <= 400);
            else
                assert (rank0 <= 200 && rank1 <= 300);
            assert (!busy || (left >= 1 && left <= 100));
        end else begin
            assert (legal);
            assert ((hold & requested) == requested);
            if (last0 != 0) assert (rank0 < last0);
            if (last1 != 0) assert (rank1 < last1);
        end
    end
endmodule
