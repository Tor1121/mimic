// SPDX-License-Identifier: Apache-2.0
// Reuse the independent structural induction. The only extra assumption
// about the host decode is proved separately on mimic_core.
module charge(input wire clk, input wire [15:0] m_dout, input wire [19:0] page_mask, page_val,
    input wire [3:0] tx_full, rx_empty, rx_top, sm_enable, input wire [127:0] rx_head,
    input wire [1:0] choose, input wire [6:0] h_addr, input wire [31:0] h_wdata,
    input wire h_we, h_re, host_sequenced);

    wire [8:0] rank, to_grant;
    wire [1:0] id;
    wire [3:0] hold, pend;
    wire [6:0] addr;
    wire fair_pages, duplicate, ask, jump, busy;
    wire [1:0] owner;
    progress p(.clk(clk), .m_dout(m_dout), .page_mask(page_mask), .page_val(page_val),
        .tx_full(tx_full), .rx_empty(rx_empty), .rx_top(rx_top),
        .sm_enable(sm_enable), .rx_head(rx_head), .choose(choose), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_we(h_we), .h_re(h_re), .host_sequenced(host_sequenced),
        .live(1'b1), .rank(rank), .to_grant(to_grant), .id(id), .hold(hold),
        .pend(pend), .addr(addr), .fair_pages(fair_pages), .duplicate(duplicate),
        .jump(jump), .busy(busy), .owner(owner), .ask(ask));

    wire fifo = h_addr>=32 && h_addr<96 && h_addr[3:1]==3;
    wire [1:0] cost = !(h_re || h_we) ? 0 : fifo ? 1 : 3;
    reg next = 0;
    reg [8:0] r, g;
    reg [1:0] paid;
    reg requested, issued, done;
    always @(posedge clk) begin
        next <= 1;
        r <= rank;
        g <= to_grant;
        paid <= cost;
        requested <= ask;
        issued <= pend[id];
        done <= jump && owner==id && !pend[id];
    end

    always @* if (!next) begin
        assume(fair_pages);
        assume(!(h_we && h_re));
        if (h_we && h_addr==7'h6b) assume(h_wdata[0]);
        if (h_we && h_addr==7'h1d) assume(h_wdata[9:8]!=id);
        if (fifo && (h_we || h_re)) begin
            assert(addr==h_addr);
`ifndef BAD_DECODE
            assume(!host_sequenced);
`endif
        end
        assert(rank <= (duplicate ? 496 : 397));
        assert(to_grant <= (duplicate ? 397 : 298));
        assert((rank!=0)==hold[id]);
        assert((to_grant!=0)==pend[id]);
    end else begin
        assert(fair_pages);
        assert(hold[id] == (requested || (r!=0 && !done)));
        assert((rank!=0)==hold[id]);
        assert((to_grant!=0)==pend[id]);
        if (requested) begin
            assert(!duplicate && rank<=397 && to_grant<=298);
            if (id!=3 && paid==0) assert(rank<=396 && to_grant<=297);
        end
        if (r!=0) assert(rank+1 <= r+paid);
        if (issued) assert(to_grant+1 <= g+paid);
    end
endmodule
