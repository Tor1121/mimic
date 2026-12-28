// Testbench shell for lockstep verification of mimic_core against the Python
// reference model. It only instantiates the core and flattens the internal
// state into wide vectors that the cocotb test can read in one go.
`default_nettype none
`timescale 1ns / 1ps

// LS_LATCH: host-written state in latches (1) or flip-flops (0); the two must
// be indistinguishable to the model
`ifndef LS_LATCH
`define LS_LATCH 0
`endif

module tb_core;
    localparam N = 4;

    reg         clk = 1'b0;
    reg         rst_n = 1'b0;
    reg  [6:0]  bus_addr = 7'd0;
    reg         bus_we = 1'b0;
    reg         bus_re = 1'b0;
    reg  [31:0] bus_wdata = 32'd0;
    wire [31:0] bus_rdata;
    reg  [15:0] pads_in = 16'd0;
    wire [15:0] pads_out;
    wire [7:0]  pads_oe;
    wire        host_irq, irq_pin_en;
    wire [7:0]  fifo_status;
    wire [3*N-1:0] hostw;
    wire [1:0]  hostnib;

    mimic_core #(.N_SM(N), .LATCH(`LS_LATCH)) dut (
        .clk(clk), .rst_n(rst_n),
        .h_addr(bus_addr), .h_we(bus_we), .h_re(bus_re), .h_hold(1'b0), .h_got(1'b1),
        .h_wdata(bus_wdata), .h_rdata(bus_rdata),
        .pads_in(pads_in), .pads_out(pads_out), .pads_oe(pads_oe),
        .host_irq(host_irq), .irq_pin_en(irq_pin_en),
        .fifo_status(fifo_status), .hostw(hostw), .hostnib(hostnib)
    );

    wire [7:0]   v_irq       = dut.irq;
    wire [31:0]  v_pin_match = dut.pin_match;
    wire         v_match_q   = dut.match_q;
    wire [N-1:0] v_sm_enable = dut.sm_enable;
    wire [11:0]  v_imem_ptr  = {dut.imem_mask, 3'd0, dut.imem_ptr};
    wire [31:0]  v_fdebug;
    assign v_fdebug = {dut.dbg_wdt, dut.dbg_txstall, 4'd0, dut.dbg_txover,
                       4'd0, dut.dbg_rxunder, 4'd0, dut.dbg_rxstall};

    wire [31:0]  v_crc_reg   = dut.u_crc.crc;
    wire [31:0]  v_seed_a    = dut.u_crc.seed_a;
    wire [31:0]  v_seed_b    = dut.u_crc.seed_b;
    wire [10:0]  v_crc_ctrl  = dut.u_crc.ctrl;
    wire [31:0]  v_crc_now   = dut.u_crc.now;
    wire [5:0]   v_crc_ctl   = {dut.u_crc.owner, dut.u_crc.was_en, dut.u_crc.vpin};

    // Manchester receiver: {bit, valid, n1, last, alt, seen, q, st, prev}
    wire [13:0]  v_mrx       = {dut.u_mrx.bit_o, dut.u_mrx.valid, dut.u_mrx.n1, dut.u_mrx.last,
                                dut.u_mrx.alt, dut.u_mrx.seen, dut.u_mrx.q, dut.u_mrx.st, dut.u_mrx.prev};

    // the store (a study: docs/store-study.md)
    wire [9:0]   v_st_ptr      = dut.u_store.ptr;
    wire         v_st_refill   = dut.u_store.refill;
    wire [15:0]  v_st_ahead    = dut.u_store.ahead;
    wire [N-1:0] v_st_pages_en = dut.u_store.pages_en;
    wire [N-1:0] v_st_pend     = dut.u_store.pend;
    wire [N-1:0] v_st_hold     = dut.u_store.hold;
    wire [2:0]   v_st_wait     = {dut.u_store.wait_q, dut.u_store.ew};
    wire [N*5-1:0] v_st_page_pins = dut.u_store.page_pins;
    wire [N*5-1:0] v_st_pend_page = dut.u_store.pend_page;
    wire [31:0]  v_st_pg = {dut.u_store.pg_busy, dut.u_store.pg_sm, dut.u_store.pg_page, dut.u_store.pg_word,
                            dut.u_store.pg_have, dut.u_store.pg_jump, dut.u_store.pg_data};
    wire [16:0]  v_st_wide = {dut.u_store.tx_wide, dut.u_store.tx_low};
    wire [39:0]  v_st_tx = {dut.u_store.tx_addr, dut.u_store.tx_end, dut.u_store.tx_sm, dut.u_store.tx_run,
                            dut.u_store.tx_have, dut.u_store.tx_word};
    wire [39:0]  v_st_rx = {dut.u_store.rx_addr, dut.u_store.rx_end, dut.u_store.rx_sm, dut.u_store.rx_run,
                            dut.u_store.rx_have, dut.u_store.rx_word};
    // looking up: the mode, and the answer under way as the TX queue will get it
    wire [2:0]   v_st_look = {dut.u_store.rx_look, dut.u_store.rx_bytes, dut.u_store.ans_have};
    wire [1:0]   v_st_writes = {dut.u_store.rx_poke, dut.u_store.rx_wr};
    wire [31:0]  v_st_ans  = !dut.u_store.ans_have ? 32'd0 :
                             dut.u_store.rx_bytes ? {24'd0, dut.u_store.ans_odd ? dut.u_store.ans[15:8] : dut.u_store.ans[7:0]}
                                                  : {dut.u_store.ans, dut.u_store.ans};
    wire [N*5-1:0]   v_pc, v_delay;
    wire [N*32-1:0]  v_x, v_y, v_isr, v_osr;
    wire [N*6-1:0]   v_isr_cnt, v_osr_cnt;
    wire [N*16-1:0]  v_exec_instr, v_div_cnt;
    wire [N*24-1:0]  v_wdt_cnt;
    wire [N*24-1:0]  v_wdt_limit;
    wire [N*8-1:0]   v_div_frac;
    wire [N-1:0]     v_sync_prev;
    wire [N*9-1:0]   v_cod;
    wire [N-1:0]     v_exec_valid, v_forced, v_phase;
    wire [N*256-1:0] v_fifo_mem;
    wire [N*3-1:0]   v_tx_rd, v_rx_rd;
    wire [N*4-1:0]   v_tx_cnt, v_rx_cnt;

    genvar g, k;
    generate
        for (g = 0; g < N; g = g + 1) begin : v
            assign v_pc[5*g +: 5]           = dut.g_sm[g].u_sm.pc;
            assign v_delay[5*g +: 5]        = dut.g_sm[g].u_sm.delay;
            assign v_x[32*g +: 32]          = dut.g_sm[g].u_sm.x;
            assign v_y[32*g +: 32]          = dut.g_sm[g].u_sm.y;
            assign v_isr[32*g +: 32]        = dut.g_sm[g].u_sm.isr;
            assign v_osr[32*g +: 32]        = dut.g_sm[g].u_sm.osr;
            assign v_isr_cnt[6*g +: 6]      = dut.g_sm[g].u_sm.isr_cnt;
            assign v_osr_cnt[6*g +: 6]      = dut.g_sm[g].u_sm.osr_cnt;
            assign v_exec_instr[16*g +: 16] = dut.g_sm[g].u_sm.exec_instr;
            assign v_div_cnt[16*g +: 16]    = dut.g_sm[g].u_sm.div_cnt;
            assign v_div_frac[8*g +: 8]     = dut.g_sm[g].u_sm.div_frac;
            assign v_sync_prev[g]           = dut.g_sm[g].u_sm.sync_prev;
            assign v_cod[9*g +: 9]          = {dut.g_sm[g].u_sm.cod_tx_flip,
                                               dut.g_sm[g].u_sm.cod_tx_run, dut.g_sm[g].u_sm.cod_tx_level,
                                               dut.g_sm[g].u_sm.cod_rx_run, dut.g_sm[g].u_sm.cod_rx_level};
            assign v_wdt_cnt[24*g +: 24]    = dut.g_sm[g].u_sm.wdt_cnt;
            assign v_wdt_limit[24*g +: 24]  = dut.g_sm[g].r_wdt_limit;
            assign v_exec_valid[g]          = dut.g_sm[g].u_sm.exec_valid;
            assign v_forced[g]              = dut.g_sm[g].u_sm.forced;
            assign v_phase[g]               = dut.g_sm[g].u_sm.phase;
            assign v_tx_rd[3*g +: 3]        = dut.g_sm[g].u_fifo.tx_rd;
            assign v_rx_rd[3*g +: 3]        = dut.g_sm[g].u_fifo.rx_rd;
            assign v_tx_cnt[4*g +: 4]       = dut.g_sm[g].u_fifo.tx_cnt;
            assign v_rx_cnt[4*g +: 4]       = dut.g_sm[g].u_fifo.rx_cnt;
            for (k = 0; k < 8; k = k + 1) begin : m
                assign v_fifo_mem[(8*g + k)*32 +: 32] = dut.g_sm[g].u_fifo.mem[k];
            end
        end
    endgenerate

`ifdef DUMP
    initial begin
        $dumpfile("tb_core.fst");
        $dumpvars(0, tb_core);
    end
`endif
    wire [16383:0] pair_lower, pair_upper;
    for (g = 0; g < 1024; g = g + 1) begin : pair_words
        assign pair_lower[16*g +: 16] = dut.u_store.mem[g];
        assign pair_upper[16*g +: 16] = dut.u_store.upper[g];
    end
endmodule
