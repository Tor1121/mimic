// SPDX-License-Identifier: Apache-2.0
// A FIFO transfer is allowed on one residue modulo three. It can
// coincide with a page issue once during an entire train of loads.
module phase_test(input wire clk, input wire [15:0] m_dout, input wire [19:0] page_mask, page_val,
    input wire [3:0] tx_full, rx_empty, rx_top, sm_enable, input wire [127:0] rx_head,
    input wire [1:0] choose, slot, input wire [6:0] h_addr, input wire [31:0] h_wdata,
    input wire h_we, h_re, host_sequenced);
    wire [1:0] id, owner, ew;
    wire [3:0] hold, pend, pages_en;
    wire [6:0] addr;
    wire fair_pages, duplicate, ask, jump, busy, wait_q, setup, go, refill, rx_at_ptr, h_bus;
    wire [2:0] delay, turns;
    wire [8:0] left;
    progress p(.clk(clk), .m_dout(m_dout), .page_mask(page_mask), .page_val(page_val),
        .tx_full(tx_full), .rx_empty(rx_empty), .rx_top(rx_top),
        .sm_enable(sm_enable), .rx_head(rx_head), .choose(choose), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_we(h_we), .h_re(h_re), .host_sequenced(host_sequenced),
        .live(1'b1), .id(id), .hold(hold), .pend(pend), .pages_en(pages_en),
        .addr(addr), .fair_pages(fair_pages), .duplicate(duplicate), .jump(jump), .busy(busy),
        .owner(owner), .ask(ask), .wait_q(wait_q), .delay(delay), .turns(turns), .left(left),
        .setup(setup), .go(go), .ew(ew), .refill(refill), .rx_at_ptr(rx_at_ptr), .h_bus(h_bus));

    reg second = 0;
    reg [1:0] saved;
    wire [1:0] phase = second ? saved : slot;
    // A jump is already in execution. Its successor's first issue
    // would be two clocks away, one for handoff and one for fetch.
    wire [2:0] until_bus = jump ? 3'd2 : delay;
    wire credit = until_bus==phase;
    wire [8:0] base = left + 99*turns;
    wire [8:0] budget = hold[id] ? base + credit : 0;
    wire [8:0] grant = pend[id] ? budget-99 : 0;
    wire fifo = h_addr>=32 && h_addr<96 && h_addr[3:1]==3;
    wire status = h_re && (h_addr==27 || h_addr==29 || h_addr==30 || h_addr==31);
    wire conflict = busy && !jump && delay==0 && h_bus;
    wire ready = fair_pages && !refill && !wait_q && ew=={go,setup};

    reg [8:0] r, g;
    reg requested, due, before_credit, lost, running;
    always @(posedge clk) begin
        second <= 1;
        saved <= phase==0 ? 2 : phase-1;
        r <= budget;
        g <= grant;
        requested <= ask;
        due <= jump && owner==id && !pend[id];
        before_credit <= credit;
        lost <= conflict;
        running <= busy;
    end

    always @* begin
        if (!second) begin
            assume(ready && slot<3);
            // Includes continuous recording away from the pointer.
            assume(!rx_at_ptr);
            assume(!(h_we && h_re));
            if (h_re || h_we) assume(fifo || status);
            if (fifo && (h_we || h_re)) begin
                assume(!host_sequenced);
`ifndef OFF_PHASE
                assume(slot==0);
`endif
                assert(h_bus && addr==h_addr);
            end
            if (status) assert(!h_bus);
        end else begin
            assert(ready);
            assert(hold[id]==(requested || (r!=0 && !due)));
            if (requested) begin
                assert(!duplicate);
                assert(budget<=397 && grant<=298);
            end
            if (r!=0) assert(budget<r);
            if (g!=0) assert(grant<g);
            // The page engine cannot lose a second clock, even if
            // additional machines join the queue after this step.
            if (running && busy && (lost || !before_credit)) assert(!credit);
        end
        assert(!busy || (left<=99 && left>=1 && delay<=2));
        assert((budget!=0)==hold[id] && (grant!=0)==pend[id]);
        assert(budget<=(duplicate ? 496 : 397));
        assert(grant<=(duplicate ? 397 : 298));
    end
endmodule
