// SPDX-License-Identifier: Apache-2.0
// Adapts the store/seq boundary from verif/formal/program/store.sv at
// 01ea03688d35dbf126e0fecf8c6b68de5ba0c408. Here setup need not drain.
// Check reset and arbitrary host induction separately from progress.
module progress(input clk, input [15:0] m_dout, input [19:0] page_mask, page_val,
    input [3:0] tx_full, rx_empty, rx_top, sm_enable, input [127:0] rx_head,
    input [1:0] choose, input [6:0] h_addr, input [31:0] h_wdata,
    input h_we, h_re, host_sequenced, live);

    reg second = 0;
    wire rst_n = second || live;
    wire [6:0] addr, sw_addr;
    wire [31:0] data, sw_data, status;
    wire [3:0] hold, pend, pages_en;
    wire [19:0] pend_page, page_pins;
    wire [4:0] pg_page;
    wire [1:0] owner, ew;
    wire [5:0] word;
    wire we, setup, go, busy, have, jump, wait_q, refill, fair_pages, h_bus, eng_imem;
    wire [9:0] rx_addr, ptr;
    wire rx_poke, rx_have, rx_look, rx_wr;
    wire idle = !setup && !go;
    // Arbitrary host target decode also covers a buffered retry, even if
    // host wires change. Only IMEM_DATA goes to the sequencer for the engine.
`ifdef TRANSFER
    wire [9:0] m_addr;
    wire m_ren, m_wen, f_page, seq_accept;
    wire [15:0] pg_data;
    wire [4:0] eng_ptr, iw_ptr;
    wire [3:0] eng_mask, iw_mask;
`endif
    wire target = h_bus ? host_sequenced : addr == 16;
    mimic_seq seq(.clk(clk), .rst_n(rst_n), .req(we && target), .req_imem(addr == 16),
        .req_addr(addr), .req_data(data),
`ifdef TRANSFER
        .imem_ptr(eng_imem ? eng_ptr : 5'b0), .imem_mask(eng_imem ? eng_mask : 4'b0),
        .iw_addr(iw_ptr), .iw_mask(iw_mask), .accept(seq_accept),
`else
        .imem_ptr(5'b0), .imem_mask(4'b0),
`endif
        .sw_setup(setup), .sw_go(go), .sw_addr(sw_addr), .sw_data(sw_data));
    mimic_store store(.m_dout(m_dout), .clk(clk), .rst_n(rst_n),
`ifdef TRANSFER
        .eng_ptr(eng_ptr), .eng_mask(eng_mask), .pg_data(pg_data), .f_page(f_page),
        .m_addr(m_addr), .m_ren(m_ren), .m_wen(m_wen),
`endif
        .h_addr(h_addr), .h_we(h_we), .h_re(h_re), .h_hold(1'b0), .h_got(1'b1), .h_wdata(h_wdata), .h_rdata(status),
        .c_addr(addr), .c_we(we), .c_wdata(data), .c_rdata(32'b0),
        .seq_idle(idle), .seq_target(target), .seq_setup(setup),
        .seq_addr(sw_addr), .seq_data(sw_data), .tx_full(tx_full), .rx_empty(rx_empty),
        .rx_top(rx_top), .rx_head(rx_head), .sm_enable(sm_enable),
        .page_mask(page_mask), .page_val(page_val), .hold(hold), .pages_en(pages_en),
        .pg_busy(busy), .pg_have(have), .pg_jump(jump), .pg_sm(owner),
        .pg_word(word), .pend(pend), .wait_q(wait_q), .refill(refill), .ew(ew),
        .fair_pages(fair_pages), .h_bus(h_bus), .eng_imem(eng_imem),
        .rx_poke(rx_poke), .rx_have(rx_have), .rx_look(rx_look), .rx_wr(rx_wr),
        .rx_addr(rx_addr), .ptr(ptr),
        .pg_page(pg_page), .pend_page(pend_page), .page_pins(page_pins));

    wire [3:0] serving = busy ? 4'b1 << owner : 0;
    // This invariant is established by reset, then preserved even with
    // arbitrary host activity. In particular, a host can queue a duplicate.
    wire shape = !(setup && go) && hold == (pend | serving) && word <= 32 &&
        (!rx_poke || rx_look) && (!rx_wr || (rx_have && rx_poke)) &&
        (busy || (!have && !hold)) && (!have || word < 32) &&
        (!jump || (busy && word == 32 && idle)) &&
        (!ew[0] || setup) && (!ew[1] || go) &&
        (!(wait_q || |ew) || (busy && word != 0 && !jump));

    // The sequencer and the next fetch overlap. If a write was deferred,
    // budget another acceptance, setup and go after the current write.
    wire [2:0] seq_delay = (setup ? 3'd2 : go ? 3'd1 : 3'd0) + (wait_q ? 3'd3 : 3'd0);
    wire [2:0] mem_delay = word == 32 || have ? 0 : refill ? 2 : 1;
    wire [2:0] delay = seq_delay > mem_delay ? seq_delay : mem_delay;
    wire [8:0] left = jump ? 1 : (32 - word)*3 + 2 + delay;

    reg [1:0] saved_id;
    wire [1:0] id = second ? saved_id : choose;
    wire [1:0] distance = id - owner;  // modulo four
    wire duplicate = serving[id] && pend[id];
    wire [2:0] turns = duplicate ? 3'd4 : {1'b0, distance};
    // At a normal jump, the next service needs only 99. If the host
    // just stopped, an RX write at its pointer can still cost one extra
    // read on the next service. It must be buffered on the jump edge,
    // or have been blocked by refill on the preceding instruction write.
    // A pointer hit in an idle-host step consumes the word or advances
    // the address, so cannot keep such a write buffered through refill.
    wire rx_at_ptr = rx_have && (!rx_look || rx_wr) && rx_addr == ptr;
    wire handoff = rx_at_ptr && (jump ? !refill :
        (busy && word == 32 && idle && !wait_q && refill));
    wire [8:0] rank = !hold[id] ? 0 : left + 99*turns + (handoff && turns != 0);
    wire [8:0] to_grant = pend[id] ? rank - 99 : 0;

    wire ask = !hold[id] && pages_en[id] && |page_mask[5*id +: 5];
    wire [4:0] asked_page = (page_pins[5*id +: 5] & ~page_mask[5*id +: 5]) |
                            (page_val[5*id +: 5] & page_mask[5*id +: 5]);
    // Host requests replace just the selected pending slot. The
    // machine's backing page-pin latch keeps its own masked value.
    wire host_load = h_we && h_addr == 7'h1d && h_wdata[9:8] == id;
    wire [4:0] old_pins = page_pins[5*id +: 5];
    wire [4:0] candidate = ask ? asked_page : pend_page[5*id +: 5];
    wire [4:0] host_page = h_wdata[4:0];
    (* keep *) wire collision = host_load && ask && asked_page != host_page;
    (* keep *) wire replacing = host_load && pend[id] && candidate != host_page;
    (* keep *) wire on_jump = host_load && jump && serving[id];
    (* keep *) wire duplicate_same = duplicate && pg_page == pend_page[5*id +: 5];
    reg [4:0] expected_pins;
    reg [8:0] previous, prev_grant;
    reg [4:0] queued_page, active_page;
    reg release_due, requested, queued, active, enabled, was_reset;
    always @(posedge clk) begin
        second <= 1;
        saved_id <= choose;
        previous <= rank;
        prev_grant <= to_grant;
        release_due <= jump && serving[id] && !pend[id];
        requested <= ask;
        expected_pins <= ask ? asked_page : old_pins;
        queued <= pend[id] || ask || host_load;
        queued_page <= host_load ? host_page : candidate;
        active <= serving[id] && !jump;
        active_page <= pg_page;
        enabled <= fair_pages;
        was_reset <= !rst_n;
    end

    always @* begin
        if (!second && rst_n) begin
            assume (shape);
            assert (h_bus || !we || (eng_imem && addr == 16) ||
                (addr >= 32 && addr < 96 && (addr[3:0] == 4 || addr[3:0] == 6)));
        end
        if (second) begin
            assert (shape);
            if (was_reset) assert (!fair_pages && !busy && !hold);
            else begin
                // No quiet-host assumption in STRUCTURE. Track one
                // symbolic ID even when the host overwrites its slot
                // on the edge that starts the next page.
                assert (old_pins == expected_pins);
                assert (hold[id] == (active || queued));
                assert (pend_page[5*id +: 5] == queued_page);
                if (active) begin
                    assert (serving[id] && pg_page == active_page);
                    assert (pend[id] == queued);
                end else if (serving[id]) begin
                    assert (queued && !pend[id] && pg_page == queued_page);
                    assert (word == 0 && !jump && !have);
                end else assert (pend[id] == queued);
            end
        end
`ifndef STRUCTURE
`ifdef POLLING
        // Store status reads take neither the bus nor an SRAM cycle.
        // STORE_DATA advances ptr. PAGE_ORDER still takes the bus slot.
        assume (live && !h_we);
        if (h_re) begin
            assume (h_addr == 7'h1b || h_addr == 7'h1d ||
                    h_addr == 7'h1e || h_addr == 7'h1f);
            assert (!h_bus);
            if (h_addr == 7'h1d) assert (status == {28'd0, hold});
        end
`elsif OCCUPY
        // A non-window read is enough to block an instruction issue.
        assume (live && !h_we && h_re && h_addr == 7'h6b);
`else
        assume (live && !h_we && !h_re);
`endif
        if (!second) begin
`ifdef PRIORITY
            assume (!fair_pages);
`else
            assume (fair_pages);
`endif
            assert (!busy || (left >= 1 && left <= 100));
            assert (rank <= (duplicate ? 496 : 397));
            assert (to_grant <= (duplicate ? 397 : 298));
            assert ((to_grant != 0) == pend[id]);
            assert ((rank != 0) == hold[id]);
        end else begin
            assert (enabled == fair_pages);
            // A ranking proof alone could be fooled by dropping a request.
            assert (hold[id] == (requested || (previous != 0 && !release_due)));
            if (active) assert (serving[id] && pg_page == active_page);
            // Even if a host duplicate names the very same page, the
            // first service cannot silently consume the second one.
            if (active && queued) assert (pend[id]);
            if (queued) begin
                assert (pend[id] || serving[id]);
                if (pend[id]) assert (pend_page[5*id +: 5] == queued_page);
                else assert (pg_page == queued_page);
            end
            if (requested) begin
                assert (!duplicate && rank <= 397 && to_grant <= 298);
                if (id != 3) assert (rank <= 396 && to_grant <= 297);
            end
            if (prev_grant != 0) assert (to_grant < prev_grant);
            if (previous != 0) assert (rank < previous);
        end
`endif
    end
`ifdef TRANSFER
    `include "words.svh"
`endif
endmodule
