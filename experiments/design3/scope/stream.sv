// SPDX-License-Identifier: Apache-2.0
// Combine the two data machines, both queue pairs and the actual SRAM
// controller. An address is needed only at phase 2. The address proof
// establishes the pin values then, including the last saved cursor.
// No assumption on the stop choice or on old SRAM data.
module stream(input clk, input [31:0] pins, input [15:0] memory,
              input [11:0] tick, input [2:0] state,
              input [15:0] last_data, earlier_data);
    localparam PRIME=0, FIRST=1, RUN=2, STOP=3, FLUSH=4, PARK=5;
    reg second = 0;
    reg [11:0] next_time;
    reg [2:0] next_mode;
    reg [15:0] next_last, next_earlier;
    reg [31:0] next_prefix;
    reg [10:0] next_y;
    wire [11:0] t = second ? next_time : tick;
    wire [1:0] phase = t[1:0];
    wire [2:0] mode = second ? next_mode : state;
    wire [15:0] previous = second ? next_last : last_data;
    wire [15:0] earlier = second ? next_earlier : earlier_data;
    wire legal = (mode==PRIME && t<4) || (mode==FIRST && t>=4 && t<8) ||
                 mode==RUN || (mode==STOP && phase!=0) || mode==FLUSH || mode==PARK;
    wire writing = mode==FIRST || mode==RUN;
    function [9:0] physical(input [9:0] index);
        physical = {index[9:5] ^ {1'b0,index[9:6]}, index[4:0]};
    endfunction
    wire [10:0] bus_position = {1'b1, physical(t[11:2])};
    wire [31:0] levels = {pins[31:22],bus_position,pins[10:0]};
    wire [26:0] expected = {bus_position, previous};
    wire [26:0] draining = {1'b1, physical(t[11:2]-10'd1), earlier};
    wire [4:0] slot = mode==PRIME ? 0 : mode==STOP ? 3+phase :
        mode==FLUSH ? 7+phase[0] : mode==PARK ? 7+(phase==2) :
        phase==0 ? (mode==FIRST ? 0 : 3) : phase-1;
    wire end_request = mode==RUN && phase==0 && pins[22];

    wire [4:0] pc, spc, delay, sdelay;
    wire [5:0] n, sn;
    wire [15:0] period, speriod;
    wire [7:0] up, down, sup, sdown;
    wire [31:0] mask, smask, source_data, data, prefix, osr, isr, y;
    wire quiet, passive, pop, push, stall, squiet, spassive, spop, spush, sstall;
    wire [31:0] tx_head, rx_head, source_head;
    wire [3:0] source_fill, tx_fill, rx_fill;
    wire [2:0] sw, sr, tw, tr, rw, rr;
    wire source_full, source_empty, tx_full, rx_full, rx_empty;
    wire link = !source_empty && !tx_full;
    wire re, we;
    wire [6:0] address;
    wire take = re && address==7'h37;
    unit0 sampler(.clk(clk), .pins(levels), .tx_count(4'd0), .rx_count(source_fill), .tx(32'd0),
        .pc(spc), .isr(prefix), .n(sn), .delay(sdelay), .period(speriod),
        .up(sup), .down(sdown), .mask(smask), .data(source_data),
        .quiet(squiet), .passive(spassive), .pop(spop), .push(spush), .stall(sstall));
    unit1 writer(.clk(clk), .pins(levels), .tx_count(tx_fill), .rx_count(rx_fill), .tx(tx_head),
        .pc(pc), .isr(isr), .osr(osr), .y(y), .n(n), .delay(delay), .period(period),
        .up(up), .down(down), .mask(mask), .data(data),
        .quiet(quiet), .passive(passive), .pop(pop), .push(push), .stall(stall));
    mimic_fifo a(.clk(clk), .rst_n(1'b1), .flush(1'b0), .join_tx(1'b0), .join_rx(1'b0),
        .tx_push(1'b0), .tx_pop(1'b0), .tx_wdata(32'd0),
        .rx_push(spush), .rx_pop(link), .rx_wdata(source_data), .rx_rdata(source_head),
        .rx_wr(sw), .rx_rd(sr), .rx_level(source_fill), .rx_empty(source_empty), .rx_full(source_full));
    mimic_fifo b(.clk(clk), .rst_n(1'b1), .flush(1'b0), .join_tx(1'b0), .join_rx(1'b0),
        .tx_push(link), .tx_pop(pop), .tx_wdata(source_head), .tx_rdata(tx_head),
        .tx_wr(tw), .tx_rd(tr), .tx_level(tx_fill), .tx_full(tx_full),
        .rx_push(push), .rx_pop(take), .rx_wdata(data), .rx_rdata(rx_head),
        .rx_wr(rw), .rx_rd(rr), .rx_level(rx_fill), .rx_empty(rx_empty), .rx_full(rx_full));

    wire m_wen, m_ren, refill, busy, waiting, have, rx_run, look, poke, wr, tx_run, tx_have, ans;
    wire [9:0] dest, pointer, addr;
    wire [15:0] value, word;
    wire [1:0] sm;
    wire [3:0] held, pend, pages;
    mimic_store store(.clk(clk), .rst_n(1'b1), .m_dout(memory),
        .h_addr(7'd0), .h_we(1'b0), .h_re(1'b0), .h_wdata(32'd0),
        .c_addr(address), .c_we(we), .c_re(re), .c_rdata(32'd0),
        .seq_idle(1'b1), .seq_target(1'b0), .seq_setup(1'b0), .seq_addr(7'd0), .seq_data(32'd0),
        .tx_full({2'd0,tx_full,1'b0}), .rx_empty({2'b11,rx_empty,source_empty}),
        .rx_top(4'd0), .rx_head({64'd0,rx_head,source_head}), .sm_enable(4'hf),
        .page_mask(20'd0), .page_val(20'd0), .pages_en(pages), .hold(held), .pend(pend),
        .m_addr(dest), .m_din(value), .m_ren(m_ren), .m_wen(m_wen),
        .refill(refill), .ptr(pointer), .pg_busy(busy), .wait_q(waiting),
        .rx_have(have), .rx_run(rx_run), .rx_addr(addr), .rx_sm(sm), .rx_word(word),
        .rx_look(look), .rx_poke(poke), .rx_wr(wr), .tx_run(tx_run), .tx_have(tx_have),
        .ans_have(ans));

    function ring(input [2:0] w, r, input occupied);
        ring = !w[2] && !r[2] && w[1:0]==(r[1:0]+{1'b0,occupied});
    endfunction
    wire s = phase==0 && mode!=PRIME;
    wire btx = mode==STOP || (mode==FLUSH && phase<3)
               || ((writing || mode==PARK) && phase==1);
    wire brx = mode==RUN && phase==0;
    wire pending = (mode==RUN || mode==STOP) && phase==1;
    wire queues = ring(sw,sr,s) && ring(tw,tr,btx) && ring(rw,rr,brx)
        && source_fill==s && (!s || source_head==previous)
        && tx_fill==btx && (!writing || !btx || tx_head==previous)
        && rx_fill==brx && (!brx || rx_head[26:0]==draining);
    wire storage = !busy && !waiting && !tx_run && !tx_have && !ans && !(|{pend,held,pages})
        && rx_run && sm==1 && look && poke && wr==pending && have==pending
        && (!pending || {addr,word}==draining[25:0]) && (!refill || phase==2);
    wire clean = quiet && squiet && {delay,sdelay,period,speriod}==0;
    wire sample_ok = spc==0 && sn==4*phase && (prefix >> (4*phase))==0;
    wire writer_ok = pc==slot && (!writing || phase<2 || osr==previous)
        && (!writing || phase!=3 || (isr[10:0]==bus_position && n==0));
    wire valid = legal && clean && sample_ok && writer_ok && queues && storage;
    wire [31:0] extended = (prefix << 4) | pins[3:0];
    wire pulls = slot==0 || slot==7;
    always @(posedge clk) begin
        second <= 1;
        next_time <= t+1;
        next_mode <= mode;
        if (mode==PRIME && phase==3) next_mode <= FIRST;
        if (mode==FIRST && phase==3) next_mode <= RUN;
        if (end_request) next_mode <= STOP;
        if (mode==STOP && phase==3) next_mode <= FLUSH;
        if (mode==FLUSH && phase==3) next_mode <= PARK;
        next_prefix <= phase==3 ? 0 : extended;
        next_last <= phase==3 ? extended[15:0] : previous;
        next_earlier <= phase==3 ? previous : earlier;
        next_y <= mode==STOP && phase==2 ? bus_position : y[10:0];
    end

    always @* if (!second) begin
        assume(valid);
        assert(passive && spassive && !sstall && !spop && spush==(phase==3));
        assert(!spush || source_data==extended);
        assert(link==s && !(source_full || tx_full || rx_full));
        assert(pop==(btx && pulls) && stall==(!btx && pulls));
        assert(push==(writing && phase==3) && (!push || data[26:0]==expected));
        assert({smask,sup,sdown,mask,down}==0);
        assert(up==(mode==STOP && phase==3 ? 8'h80 : 8'd0));
        assert(!we && re==brx && take==brx);
        assert(m_wen==pending && m_ren==refill);
        assert(!m_wen || {dest,value}==draining[25:0]);
        assert(!m_ren || dest==pointer);
    end else begin
        assert(valid && prefix==next_prefix);
        assert(y[10:0]==next_y);
    end
endmodule
