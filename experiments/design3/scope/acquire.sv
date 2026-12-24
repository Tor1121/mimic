// SPDX-License-Identifier: Apache-2.0
// A one-clock induction over the sampler, writer, both FIFO pairs and
// store. The input samples, stop signal and old SRAM read port are free.
// phase 0 is the link clock. phase 9 pushes the tenth sample.
module acquire(
    input clk, input [31:0] pins, input [15:0] memory,
    input [3:0] phase, input [2:0] mode,
    input [9:0] cursor, input [29:0] previous
);
    localparam START=0, RUN=1, WRAP=2, FREEZE=3, DRAIN=4, DROP=5;
    reg second = 0;
    reg [3:0] next_phase;
    reg [2:0] next_mode;
    reg [9:0] next_cursor;
    reg [29:0] next_previous;
    reg [31:0] next_prefix;
    wire [3:0] p = second ? next_phase : phase;
    wire [2:0] m = second ? next_mode : mode;
    wire [9:0] c = second ? next_cursor : cursor;
    wire [29:0] prev = second ? next_previous : previous;
    wire first = m==START;
    wire writing = m==RUN;
    wire wrapping = m==WRAP;
    wire frozen = m>=FREEZE;
    wire last = c==1022;
    wire stop = pins[16];
    wire test_stop = wrapping || (writing && p==9 && !last);
    wire legal = p<=9 && !c[0] && (
        (first && c==0) || writing || (wrapping && p==0 && c==0) ||
        (m==FREEZE && p<=1) || m==DRAIN || (m==DROP && (p==2 || p==3)));
    wire [31:0] position = 1023-c;
    wire [31:0] before_decrement = position - (p>=6) - (p==9);
    wire [4:0] slot =
        first ? (p<3 ? p : 3) : wrapping ? 12 :
        m==FREEZE ? 13 : m==DRAIN ? 14 : m==DROP ? 15 :
        p<=1 ? 3 : (p==9 && !last) ? 12 : p+2;

    wire [31:0] sx, sy, prefix, sosr, ss, source_data;
    wire [31:0] x, y, isr, osr, state, data, rx_head, tx_head, link_head;
    wire [4:0] spc, pc;
    wire [15:0] scount, count;
    wire [7:0] sfrac, frac, irq, clr, sirq, sclr;
    wire [31:0] smask, sdir, mask, dir;
    wire [4:0] spage, page;
    wire sheld, sflip, held, flip, sstall, stall;
    wire source_empty, source_full, full, empty, tx_full, tx_empty;
    wire [3:0] source_fill, fill, tx_fill;
    wire [2:0] sw, sr, tw, tr, rw, rr;
    wire push, pop, source_push, source_pop;
    // This is the enabled, uncontended link in mimic_core. No host
    // operation and no FIFO clear or join is allowed during capture.
    wire link = !source_empty && !tx_full;
    wire [6:0] address;
    wire re, we;
    wire take = re && address==7'h37;
    mimic_fifo samples(.clk(clk), .rst_n(1'b1), .flush(1'b0), .join_tx(1'b0), .join_rx(1'b0),
        .tx_push(1'b0), .tx_pop(1'b0), .tx_wdata(32'd0),
        .rx_push(source_push), .rx_pop(link), .rx_wdata(source_data), .rx_rdata(link_head),
        .rx_wr(sw), .rx_rd(sr), .rx_level(source_fill), .rx_empty(source_empty), .rx_full(source_full));
    mimic_fifo buffer(.clk(clk), .rst_n(1'b1), .flush(1'b0), .join_tx(1'b0), .join_rx(1'b0),
        .tx_push(link), .tx_pop(pop), .tx_wdata(link_head), .tx_rdata(tx_head),
        .tx_wr(tw), .tx_rd(tr), .tx_level(tx_fill), .tx_empty(tx_empty), .tx_full(tx_full),
        .rx_push(push), .rx_pop(take), .rx_wdata(data), .rx_rdata(rx_head),
        .rx_wr(rw), .rx_rd(rr), .rx_level(fill), .rx_empty(empty), .rx_full(full));

    reg [15:0] image [0:31];
    initial $readmemh("write.hex", image);
    sampler a(
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0), .cod_lvl(1'b0),
        .mrx_valid(1'b0), .mrx_bit(1'b0), .force_valid(1'b0), .force_instr(16'd0),
`ifdef DIRECT
        .direct_instr(16'd0), .pio_options(3'd0),
`else
        .pio_options(2'd0),
`endif
        .cfg_clkdiv(32'h00010000), .cfg_execctrl(32'h00000000), .cfg_shiftctrl(32'h01e90000),
        .cfg_pinctrl(32'd0), .cfg_extctrl(32'd0), .cfg_wdt_limit(24'd0),
        .pc_o(spc), .mem_instr(16'h4003), .pins(pins), .pad_oe(8'd0), .irq(8'd0),
        .rx_full(source_full), .rx_level(source_fill), .tx_empty(1'b1), .tx_data(32'd0),
        .tx_level(4'd0), .tx_pop(source_pop), .rx_push(source_push), .rx_data(source_data),
        .pins_mask(smask), .dirs_mask(sdir), .crc_send(1'b0), .crc_send_bit(1'b0),
        .pages_en(1'b0), .page_mask(spage), .irq_set(sirq), .irq_clr(sclr),
        .dbg_state(ss), .div_cnt(scount), .div_frac(sfrac), .cod_tx_flip(sflip), .held_valid(sheld),
        .stall(sstall), .dbg_x(sx), .dbg_y(sy), .dbg_isr(prefix), .dbg_osr(sosr));
    writer b(
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0), .cod_lvl(1'b0),
        .mrx_valid(1'b0), .mrx_bit(1'b0), .force_valid(1'b0), .force_instr(16'd0),
`ifdef DIRECT
        .direct_instr(16'd0), .pio_options(3'd0),
`else
        .pio_options(2'd0),
`endif
        .cfg_clkdiv(32'h00010000), .cfg_execctrl(32'h1000c180), .cfg_shiftctrl(32'h01090000),
        .cfg_pinctrl(32'd0), .cfg_extctrl(32'h00000800), .cfg_wdt_limit(24'd0),
        .pc_o(pc), .mem_instr(image[pc]), .pins(pins), .pad_oe(8'd0), .irq(8'd0),
        .rx_full(full), .rx_level(fill), .tx_empty(tx_empty), .tx_data(tx_head),
        .tx_level(tx_fill), .tx_pop(pop), .rx_push(push), .rx_data(data),
        .pins_mask(mask), .dirs_mask(dir), .crc_send(1'b0), .crc_send_bit(1'b0),
        .pages_en(1'b0), .page_mask(page), .irq_set(irq), .irq_clr(clr), .dbg_state(state),
        .div_cnt(count), .div_frac(frac), .cod_tx_flip(flip), .held_valid(held), .stall(stall),
        .dbg_x(x), .dbg_y(y), .dbg_isr(isr), .dbg_osr(osr));

    wire m_wen, m_ren, refill, busy, waiting, have, rx_run, look, poke, wr, tx_run, tx_have, ans;
    wire [9:0] dest, pointer, addr;
    wire [15:0] value, word;
    wire [1:0] sm;
    wire [3:0] hold_machines, pend, pages;
    mimic_store store(
        .clk(clk), .rst_n(1'b1), .m_dout(memory),
        .h_addr(7'd0), .h_we(1'b0), .h_re(1'b0), .h_wdata(32'd0),
        .c_addr(address), .c_we(we), .c_re(re), .c_rdata(32'd0),
        .seq_idle(1'b1), .seq_target(1'b0), .seq_setup(1'b0), .seq_addr(7'd0), .seq_data(32'd0),
        .tx_full({2'd0,tx_full,1'b0}), .rx_empty({2'b11,empty,source_empty}),
        .rx_top(4'd0), .rx_head({64'd0,rx_head,link_head}), .sm_enable(4'd7),
        .page_mask(20'd0), .page_val(20'd0), .pages_en(pages), .hold(hold_machines), .pend(pend),
        .m_addr(dest), .m_din(value), .m_ren(m_ren), .m_wen(m_wen),
        .refill(refill), .ptr(pointer), .pg_busy(busy), .wait_q(waiting),
        .rx_have(have), .rx_run(rx_run), .rx_addr(addr), .rx_sm(sm), .rx_word(word),
        .rx_look(look), .rx_poke(poke), .rx_wr(wr), .tx_run(tx_run), .tx_have(tx_have),
        .ans_have(ans));

    // Relate the loaded program to a ten-clock schedule. No choice of
    // sample data, memory output or stop signal is constrained here.
    wire [31:0] packed_word = {2'b00, prev};
    wire [31:0] shifted = packed_word >> 15;
    wire [31:0] newer = {6'b111111, c, packed_word[15:0]};
    wire [31:0] older = {6'b111111, c+10'd1, shifted[15:0]};
    wire s_waiting = !first && p==0;
    wire t_waiting = first ? p==0 : (p==1 || (p==2 && m==DRAIN));
    wire r_waiting = writing && (p==4 || p==8);
    wire pending = writing && (p==5 || p==9);
    wire [31:0] expected = p>=7 ? older : newer;
    function pointers;
        input [2:0] w, r;
        input filled;
        begin
            pointers = !w[2] && !r[2] && w[1:0]==(r[1:0]+{1'b0,filled});
        end
    endfunction
    wire queues = pointers(sw,sr,s_waiting) && pointers(tw,tr,t_waiting) && pointers(rw,rr,r_waiting)
        && (source_fill==s_waiting) && (!s_waiting || link_head==packed_word)
        && (tx_fill==t_waiting) && (!t_waiting || tx_head==(first ? 1023 : packed_word))
        && (fill==r_waiting) && (!r_waiting || rx_head==expected);
    wire storage = !busy && !waiting && !tx_run && !tx_have && !ans && !(|{pend,hold_machines,pages})
        && rx_run && sm==1 && look && poke && wr==pending && have==pending
        && (!pending || {addr,word}==expected[25:0])
        && (!refill || (p==0 || p==6));
    wire clean = {ss[27:25],ss[20:16],scount,sfrac,sheld,sflip}==0 &&
                 {state[27:25], state[20:16],count,frac,held,flip}==0;
    wire sampling = spc==0 && ss[5:0]==3*p && (prefix >> (3*p))==0;
    wire writer_ok = pc==slot &&
        (first ? ((p<2 || x==1023) && (p<3 || y==1023) && (p!=1 || osr==1023))
         : (x==1023 && y==(writing ? before_decrement : position))) &&
        (!writing || (p<2 || p>4 || osr==packed_word)) &&
        (!writing || (p<5 || p>7 || osr==shifted)) &&
        (!writing || ((p!=3 && p!=7) || (isr==~before_decrement && state[5:0]==0)));
    wire valid = legal && clean && sampling && writer_ok && queues && storage;

    wire [31:0] extended = (prefix << 3) | pins[2:0];
    always @(posedge clk) begin
        second <= 1;
        next_phase <= p==9 ? 0 : p+1;
        next_previous <= p==9 ? extended[29:0] : prev;
        next_prefix <= p==9 ? 0 : extended;
        next_cursor <= writing && p==9 ? c+2 : c;
        next_mode <= m;
        if (first && p==9) next_mode <= RUN;
        if (writing && p==9 && last) next_mode <= WRAP;
        if (test_stop) next_mode <= stop ? FREEZE : RUN;
        if (m==FREEZE || m==DROP) next_mode <= DRAIN;
        if (m==DRAIN && t_waiting) next_mode <= DROP;
    end
    always @* if (!second) begin
        assume(valid);
        assert(!sstall && !source_pop && source_push==(p==9));
        assert(!source_push || source_data==extended);
        assert(link==s_waiting && !(source_full || tx_full || full));
        assert(pop==(t_waiting && m!=FREEZE));
        assert(stall==((slot==3 || slot==14) && !t_waiting));
        assert(push==(writing && (p==3 || p==7)));
        assert(!push || data==expected);
        assert({smask,sdir,spage,sirq,sclr,mask,dir,page,clr}==0);
        assert(irq==(m==FREEZE ? 8'd2 : 8'd0));
        assert(!we && re==r_waiting && take==r_waiting);
        assert(m_wen==pending && m_ren==refill);
        assert(!m_wen || {dest,value}==expected[25:0]);
        assert(!m_ren || dest==pointer);
    end else begin
        assert(valid);
        assert(prefix==next_prefix);
    end
endmodule
