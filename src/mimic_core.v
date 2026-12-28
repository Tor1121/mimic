// SPDX-License-Identifier: Apache-2.0
//
// mimic_core: state machines, instruction memory, FIFOs, pins, IRQ flags and
// the register block, behind a simple synchronous register bus.
//
// Bus: `bus_we` writes `bus_wdata` to register `bus_addr` at the clock edge.
// `bus_rdata` is combinational from `bus_addr`; `bus_re` marks a read that
// should have its side effect (popping an RX FIFO, advancing IMEM_PTR).
//
// The register map is in sw/mimic/regs.py (mimic_regs.vh is generated from it)
// and is described in docs/registers.md.

`default_nettype none

module mimic_core #(
    parameter N_SM       = 4,
    parameter FIFO_LOG2  = 2,        // 4-deep TX and RX FIFOs
    parameter LATCH      = 1         // host-written state in latches (1) or flip-flops (0)
) (
    input  wire        clk,
    input  wire        rst_n,

    input  wire [6:0]  h_addr,       // the host's accesses; the store (u_store) hands them on, or its own
    input  wire        h_we,
    input  wire        h_re,
    input  wire [31:0] h_wdata,
    output wire [31:0] h_rdata,

    input  wire [15:0] pads_in,      // {ui_in[7:0], uio_in[7:0]}
    output wire [15:0] pads_out,     // {uo_out[7:0], uio_out[7:0]}
    output wire [7:0]  pads_oe,      // uio_oe[7:0]

    output wire        host_irq,
    output wire        irq_pin_en,
    output wire [7:0]  fifo_status,  // {TX not full [3:0], RX not empty [3:0]}
    output wire [3*N_SM-1:0] hostw,  // per machine: {read top bytes, FIFO access width code}
    output wire [1:0]  hostnib,      // FIFO data four bits to an SPI clock: {reads, writes}
    output wire        hostfilt,     // the host port filters SCK and CSn
    // a host read over SPI takes time: a copy first, the side effect later
    input  wire        h_hold,       // the host has a copy of the word at h_addr and has not removed it yet
    input  wire        h_got         // with h_re on an RX FIFO: there was a word to copy
);
    `include "mimic_regs.vh"

    // The host and the store engine share one bus access per clock.
    wire [6:0]  bus_addr;
    wire        bus_we, bus_re;
    wire [31:0] bus_wdata;
    reg  [31:0] bus_rdata;
    wire        st_imem;                 // the engine writes a program word, to its own place
    wire [4:0]  st_ptr;
    wire [N_SM-1:0] st_mask, st_hold, st_pages_en;
    wire [N_SM*5-1:0] f_page_val, f_page_mask;
    wire [N_SM-1:0] f_rx_top;

    localparam IMEM_SIZE = 32;       // instruction words per machine

    // ------------------------------------------------------ global registers
    reg [N_SM-1:0] sm_enable;
    reg [7:0]      irq;
    reg [N_SM-1:0] dbg_rxstall, dbg_rxunder, dbg_txover, dbg_txstall, dbg_wdt;
    wire [15:0]    inte;
    wire [4:0]     syscfg;
    wire [15:0]    sync_bypass;
    wire [15:0]    out_inv, in_inv;   // pad overrides
    wire [7:0]     oe_inv;
    reg [15:0]     pad_out;
    reg [7:0]      pad_oe;
    reg [15:0]     sync0, sync1;
    // ------------------------------------------------------ write sequencer
    // State that only the host writes (the configuration registers and the
    // instruction memories) is kept in latches, see mimic_cfg.v. A write to
    // any of it passes through this sequencer, which holds the word and its
    // address still for three clocks: sw_setup, then sw_go, during which the
    // addressed latch is open, then one more. A write arriving during the
    // first two is ignored; over SPI, writes are at least 16 clocks apart.
    wire           sw_setup, sw_go, sw_accept;
    wire [6:0]     sw_addr;
    wire [31:0]    sw_data;

    // Instruction memory: one 32-word memory per machine. The host writes a
    // word to any set of them at once (imem_mask).
    reg [4:0]      imem_ptr;
    reg [N_SM-1:0] imem_mask;
    wire [4:0]     iw_addr;
    wire [N_SM-1:0] iw_mask;

    // --------------------------------------------------------- address decode
    wire [6:0]  sm_rel   = bus_addr - A_SM_BASE;
    wire [2:0]  sm_index = sm_rel[6:4];
    wire [3:0]  sm_off   = sm_rel[3:0];
    wire        sel_sm   = (bus_addr >= A_SM_BASE) && (sm_index < N_SM);
    // Read data is chosen by the host's own address lines, also in a clock in
    // which the engine has the bus: the SPI block looks at it one clock before
    // it says "read", and must find the register it named.
    wire [6:0]  rd_rel    = h_addr - A_SM_BASE;
    wire [2:0]  rd_index  = rd_rel[6:4];
    wire [3:0]  rd_off    = rd_rel[3:0];
    wire        rd_sel_sm = (h_addr >= A_SM_BASE) && (rd_index < N_SM);
    wire        wr       = bus_we;
    wire        wr_glob  = bus_we & ~sel_sm;

    // the same decode of the sequencer's address
    wire [6:0]  sw_rel    = sw_addr - A_SM_BASE;
    wire [2:0]  sw_index  = sw_rel[6:4];
    wire [3:0]  sw_off    = sw_rel[3:0];
    wire        sw_sel_sm = (sw_addr >= A_SM_BASE) && (sw_index < N_SM);
    wire        sw_imem   = (sw_addr == A_IMEM_DATA);

    reg [7:0] pio_compat; reg [15:0] input_stage;
    wire        loopback = syscfg[SYSCFG_LOOPBACK_LSB];
    // Loopback reads driven pads directly. A released bidirectional pad reads high.
    wire [15:0] drv_out = pad_out ^ out_inv;
    wire [7:0]  drv_oe  = pad_oe ^ oe_inv;
    wire [15:0] raw_in = (loopback ? {drv_out[15:8], (drv_out[7:0] & drv_oe) | ~drv_oe}
                                   : pads_in) ^ in_inv;
    wire [15:0] sampled = (sync1 & ~sync_bypass) | (raw_in & sync_bypass);
    wire [15:0] phys = pio_compat[PIO_COMPAT_INPUT_STAGE_LSB] ? input_stage : sampled;
    wire        crc_ok, crc_send_bit;
    wire [N_SM-1:0] crc_send, aux_send;
    wire aux_ok, aux_send_bit;
    reg [N_SM-1:0] crc_route;
    // ... and pin 27 "the pair is driven": not both lines of the pair of
    // pads named in CODER_CTRL are low
    wire [11:0] cod_ctrl;
    wire [16:0] phys_x = {1'b0, phys};
    wire [4:0]  cod_pair = {1'b0, cod_ctrl[CODER_PAIR_LSB +: 4]};
    // With Manchester reception it means a frame is arriving on the selected pad.
    wire        mrx_valid, mrx_bit, mrx_frame;
    wire [N_SM-1:0] mrx_take;       // (only machine 0's can be 1)
    wire        cod_manch = cod_ctrl[CODER_MANCH_LSB];
    wire        line_on = cod_ctrl[CODER_PAIR_EN_LSB]
                          & (cod_manch ? mrx_frame : (phys_x[cod_pair] | phys_x[cod_pair + 5'd1]));
    // Pins 26 and 30 report masked matches one clock later. Empty masks give zero.
    // Register both results to keep the comparisons out of the pad-to-pad path.
    wire [31:0] pin_match;
    reg         match_q;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) match_q <= 1'b0;
        else        match_q <= (pin_match[31:16] != 16'd0)
                               && ((phys ^ pin_match[15:0]) & pin_match[31:16]) == 16'd0;
    end
    wire [31:0] pin_match_b;
    reg match_b_q;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) match_b_q <= 1'b0;
        else match_b_q <= (pin_match_b[31:16] != 16'd0)
                          && ((phys ^ pin_match_b[15:0]) & pin_match_b[31:16]) == 16'd0;
    end
    wire [7*N_SM-1:0] output_modes;
    wire [15:0] virtual_pins = {1'b0, match_b_q, aux_send_bit, aux_ok, line_on, match_q, crc_send_bit, crc_ok, irq};
    wire [31:0] pins = {pio_compat[PIO_COMPAT_PAD_INPUTS_LSB] ? 16'd0 : virtual_pins, phys};
    wire [N_SM*16-1:0] f_pins_val, f_pins_mask;
    wire [N_SM*8-1:0]  f_dirs_val, f_dirs_mask;
    wire [N_SM*8-1:0]  f_irq_set, f_irq_clr;
    wire [N_SM*4-1:0]  f_tx_level, f_rx_level;
    wire [N_SM*32-1:0] f_rdata;
    wire [N_SM-1:0] sm_txstall, sm_rxstall, sm_wdt_fire;
    wire [N_SM*3-1:0] f_vpin_val, f_vpin_mask;
    wire [N_SM-1:0] crc_step, crc_step_bit, crc_sent;
    wire [N_SM-1:0] tx_empty, tx_full, rx_empty, rx_full;

    // FIFO links. Machine g with EXTCTRL.TXLINK set takes the words of its TX
    // FIFO from the RX FIFO of machine g-1 (machine 0 from the last one): one
    // word a clock, whenever there is one and there is room. The host keeps
    // its access: a clock in which it writes that TX FIFO or reads that RX
    // FIFO is the host's, and the link waits. Over SPI a read of an RX FIFO
    // begins when its word is copied, and ends when it is removed (h_hold).
    // Nothing moves while either FIFO is being flushed.
    wire [N_SM*32-1:0] rx_head;                 // word at the head of each RX FIFO
    wire [N_SM-1:0] link_en, link_move, fifo_flush, host_txf, host_rxf;
    wire [N_SM-1:0] rx_held;                    // the host has a copy of the word at the head of this RX FIFO
    wire [N_SM-1:0] rx_miss;                    // the host's read of it found nothing: remove nothing

    wire [N_SM-1:0] ctrl_restart     = (wr_glob && bus_addr == A_CTRL)
                                       ? bus_wdata[CTRL_SM_RESTART_LSB +: N_SM] : {N_SM{1'b0}};
    wire [N_SM-1:0] ctrl_div_restart = (wr_glob && bus_addr == A_CTRL)
                                       ? bus_wdata[CTRL_CLKDIV_RESTART_LSB +: N_SM] : {N_SM{1'b0}};

    genvar g;
    generate
        for (g = 0; g < N_SM; g = g + 1) begin : g_sm
            // configuration registers of this machine
            wire [31:0] r_clkdiv, r_exec_base, r_shiftctrl, r_pinctrl, r_extctrl;
            wire [23:0] r_wdt_limit;
            wire [31:0] r_execctrl = {r_exec_base[31:24], output_modes[7*g +: 7], r_exec_base[16:0]};
            wire        mine      = sel_sm && (sm_index == g);
            wire        sw_mine   = sw_sel_sm && (sw_index == g);
            wire        force_v   = wr && mine && (sm_off == A_SM_INSTR);
            wire        host_push = wr && mine && (sm_off == A_SM_TXF);
            localparam [2:0] SELF = g;
            localparam [6:0] RXF = A_SM_BASE + {SELF, A_SM_RXF};
            wire        host_pop  = bus_re && mine && (sm_off == A_SM_RXF) && !rx_miss[g];
            assign rx_held[g] = h_hold && (h_addr == RXF);
            assign rx_miss[g] = h_re && (h_addr == RXF) && !h_got;
            // a change of the FIFO join bits empties both FIFOs as it lands
            wire        flush     = sw_setup && sw_mine && (sw_off == A_SM_SHIFTCTRL)
                                    && (sw_data[31:30] != r_shiftctrl[31:30]);
            wire        sm_pop, sm_push, exec_stalled;
            wire [31:0] sm_push_data, tx_rdata, rx_rdata;

            localparam integer PREV = (g + N_SM - 1) % N_SM;
            localparam integer NEXT = (g + 1) % N_SM;
            assign rx_head[32*g +: 32] = rx_rdata;
            // A chain, not a ring: machine 0 has no machine before it. With
            // the wrap from the last machine to the first, the placer could
            // not lay the four out in a row, and global routing overflow was
            // at least sixty times higher (docs/architecture.md, "FIFO links").
            assign link_en[g]    = (g != 0) & r_extctrl[EXTCTRL_TXLINK_LSB];
            assign fifo_flush[g] = flush;
            assign host_txf[g]   = host_push;
            assign host_rxf[g]   = host_pop;
            assign link_move[g]  = link_en[g] & ~rx_empty[PREV] & ~tx_full[g]
                                   & ~host_txf[g] & ~host_rxf[PREV] & ~rx_held[PREV]
                                   & ~fifo_flush[g] & ~fifo_flush[PREV];
            wire [31:0] pv, pm, dv, dm, d_x, d_y, d_isr, d_osr, d_state;
            wire [15:0] cur_instr;
            wire [4:0]  pc;
            wire [3:0]  txl, rxl;

            mimic_cfg #(.RESET(CLKDIV_RESET), .MASK(CLKDIV_WMASK), .LATCH(LATCH)) u_clkdiv (
                .clk(clk), .rst_n(rst_n), .d(sw_data), .q(r_clkdiv),
                .setup(sw_setup & sw_mine & (sw_off == A_SM_CLKDIV)),
                .go(sw_go & sw_mine & (sw_off == A_SM_CLKDIV)));
            mimic_cfg #(.RESET(EXECCTRL_RESET), .MASK(EXECCTRL_WMASK), .LATCH(LATCH)) u_execctrl (
                .clk(clk), .rst_n(rst_n), .d(sw_data), .q(r_exec_base),
                .setup(sw_setup & sw_mine & (sw_off == A_SM_EXECCTRL)),
                .go(sw_go & sw_mine & (sw_off == A_SM_EXECCTRL)));
            mimic_cfg #(.RESET(SHIFTCTRL_RESET), .MASK(SHIFTCTRL_WMASK), .LATCH(LATCH)) u_shiftctrl (
                .clk(clk), .rst_n(rst_n), .d(sw_data), .q(r_shiftctrl),
                .setup(sw_setup & sw_mine & (sw_off == A_SM_SHIFTCTRL)),
                .go(sw_go & sw_mine & (sw_off == A_SM_SHIFTCTRL)));
            mimic_cfg #(.RESET(PINCTRL_RESET), .LATCH(LATCH)) u_pinctrl (
                .clk(clk), .rst_n(rst_n), .d(sw_data), .q(r_pinctrl),
                .setup(sw_setup & sw_mine & (sw_off == A_SM_PINCTRL)),
                .go(sw_go & sw_mine & (sw_off == A_SM_PINCTRL)));
            mimic_cfg #(.RESET(EXTCTRL_RESET), .MASK(EXTCTRL_WMASK), .LATCH(LATCH)) u_extctrl (
                .clk(clk), .rst_n(rst_n), .d(sw_data), .q(r_extctrl),
                .setup(sw_setup & sw_mine & (sw_off == A_SM_EXTCTRL)),
                .go(sw_go & sw_mine & (sw_off == A_SM_EXTCTRL)));
            mimic_cfg #(.W(24), .LATCH(LATCH)) u_wdt_limit (
                .clk(clk), .rst_n(rst_n), .d(sw_data[23:0]), .q(r_wdt_limit),
                .setup(sw_setup & sw_mine & (sw_off == A_SM_WDT_LIMIT)),
                .go(sw_go & sw_mine & (sw_off == A_SM_WDT_LIMIT)));

            // this machine's instruction memory
            wire [16*IMEM_SIZE-1:0] mem;
            genvar w;
            for (w = 0; w < IMEM_SIZE; w = w + 1) begin : g_word
                mimic_cfg #(.W(16), .LATCH(LATCH)) u_word (
                    .clk(clk), .rst_n(rst_n), .d(sw_data[15:0]), .q(mem[16*w +: 16]),
                    .setup(sw_setup & sw_imem & iw_mask[g] & (iw_addr == w)),
                    .go(sw_go & sw_imem & iw_mask[g] & (iw_addr == w)));
            end
            wire [15:0] mem_instr = mem[16*pc +: 16];
            assign hostw[3*g +: 3] = r_extctrl[EXTCTRL_HOSTW_LSB +: 3];
            assign f_rx_top[g]     = r_extctrl[EXTCTRL_HOSTRX_TOP_LSB];

            mimic_fifo #(.DEPTH_LOG2(FIFO_LOG2)) u_fifo (
                .clk(clk), .rst_n(rst_n), .flush(flush),
                .join_tx(r_shiftctrl[SHIFTCTRL_FJOIN_TX_LSB]),
                .join_rx(r_shiftctrl[SHIFTCTRL_FJOIN_RX_LSB]),
                .tx_push(host_push | link_move[g]),
                .tx_wdata(link_move[g] ? rx_head[32*PREV +: 32] : bus_wdata), .tx_pop(sm_pop),
                .tx_rdata(tx_rdata), .tx_empty(tx_empty[g]), .tx_full(tx_full[g]),
                .tx_level(txl),
                .rx_push(sm_push), .rx_wdata(sm_push_data), .rx_pop(host_pop | link_move[NEXT]),
                .rx_rdata(rx_rdata), .rx_empty(rx_empty[g]), .rx_full(rx_full[g]),
                .rx_level(rxl)
            );

            // only machine 0, the head of the FIFO chain, is wired to the
            // Manchester receiver: to all four, the wires alone cost routing
            // the chip does not have
            mimic_sm #(.SM_ID(g), .MRX(g == 0), .SUPPORT_COMPAT(1)) u_sm (
                .clk(clk), .rst_n(rst_n),
                .en(sm_enable[g] & ~st_hold[g]),
                .restart(ctrl_restart[g]),
                .clkdiv_restart(ctrl_div_restart[g]), .pad_oe(drv_oe),
                .cod_nrzi(cod_ctrl[CODER_NRZI_LSB]), .cod_stuff(cod_ctrl[CODER_STUFF_LSB +: 3]),
                .cod_idle(cod_ctrl[CODER_IDLE_LSB]), .cod_manch(cod_ctrl[CODER_MANCH_LSB]),
                .cod_lvl(cod_ctrl[CODER_LEVELS_LSB]),
                .mrx_valid(mrx_valid), .mrx_bit(mrx_bit), .mrx_take(mrx_take[g]),
                .pio_options({pio_compat[7:6], pio_compat[2:1]}), .force_valid(force_v), .force_instr(bus_wdata[15:0]),
                .cfg_clkdiv(r_clkdiv), .cfg_execctrl(r_execctrl),
                .cfg_shiftctrl(r_shiftctrl), .cfg_pinctrl(r_pinctrl),
                .cfg_extctrl(r_extctrl), .cfg_wdt_limit(r_wdt_limit),
                .pc_o(pc), .mem_instr(mem_instr),
                .pins(pins), .pads_now(sampled), .irq(irq),
                .tx_empty(tx_empty[g]), .tx_data(tx_rdata), .tx_level(txl),
                .tx_pop(sm_pop),
                .rx_full(rx_full[g]), .rx_level(rxl),
                .rx_push(sm_push), .rx_data(sm_push_data),
                .pins_val(pv), .pins_mask(pm), .dirs_val(dv), .dirs_mask(dm),
                .crc_send(crc_send[g] | aux_send[g]),
                .crc_send_bit(crc_route[g] ? aux_send_bit : crc_send_bit),
                .crc_step(crc_step[g]), .crc_step_bit(crc_step_bit[g]), .crc_sent(crc_sent[g]),
                .crc_pins_val(f_vpin_val[3*g +: 3]), .crc_pins_mask(f_vpin_mask[3*g +: 3]),
                .pages_en(st_pages_en[g]),
                .page_val(f_page_val[5*g +: 5]), .page_mask(f_page_mask[5*g +: 5]),
                .irq_set(f_irq_set[8*g +: 8]), .irq_clr(f_irq_clr[8*g +: 8]),
                .txstall(sm_txstall[g]), .rxstall(sm_rxstall[g]),
                .wdt_fire(sm_wdt_fire[g]),
                .cur_instr(cur_instr), .exec_stalled(exec_stalled),
                .dbg_x(d_x), .dbg_y(d_y), .dbg_isr(d_isr), .dbg_osr(d_osr),
                .dbg_state(d_state)
            );

            assign f_pins_val [16*g +: 16] = pv[15:0];
            assign f_pins_mask[16*g +: 16] = pm[15:0];
            assign f_dirs_val [8*g +: 8]   = dv[7:0];
            assign f_dirs_mask[8*g +: 8]   = dm[7:0];
            assign f_tx_level [4*g +: 4]   = txl;
            assign f_rx_level [4*g +: 4]   = rxl;

            // read data of this machine's register block
            reg [31:0] rd;
            always @* begin
                case (rd_off)
                    A_SM_CLKDIV:    rd = r_clkdiv;
                    A_SM_EXECCTRL:  rd = {exec_stalled, r_execctrl[30:0]};
                    A_SM_SHIFTCTRL: rd = r_shiftctrl;
                    A_SM_ADDR:      rd = {27'd0, pc};
                    A_SM_INSTR:     rd = {16'd0, cur_instr};
                    A_SM_PINCTRL:   rd = r_pinctrl;
                    A_SM_RXF:       rd = rx_empty[g] ? 32'd0 : rx_rdata;
                    A_SM_EXTCTRL:   rd = r_extctrl;
                    A_SM_DBG_X:     rd = d_x;
                    A_SM_DBG_Y:     rd = d_y;
                    A_SM_DBG_ISR:   rd = d_isr;
                    A_SM_DBG_OSR:   rd = d_osr;
                    A_SM_DBG_STATE: rd = d_state;
                    default:        rd = 32'd0;
                endcase
            end
            assign f_rdata[32*g +: 32] = rd;
        end
    endgenerate

    // ------------------------------------------- merge of shared-state writes
    // pads: the highest-numbered machine that writes a pin wins
    reg [15:0] pad_out_n;
    reg [7:0]  pad_oe_n;
    reg [7:0]  irq_set_all, irq_clr_all;
    integer m;
    always @* begin
        pad_out_n = pad_out;
        pad_oe_n = pad_oe;
        irq_set_all = 8'd0;
        irq_clr_all = 8'd0;
        for (m = 0; m < N_SM; m = m + 1) begin
            pad_out_n = (pad_out_n & ~f_pins_mask[16*m +: 16])
                        | (f_pins_val[16*m +: 16] & f_pins_mask[16*m +: 16]);
            pad_oe_n = (pad_oe_n & ~f_dirs_mask[8*m +: 8])
                       | (f_dirs_val[8*m +: 8] & f_dirs_mask[8*m +: 8]);
            irq_set_all = irq_set_all | f_irq_set[8*m +: 8];
            irq_clr_all = irq_clr_all | f_irq_clr[8*m +: 8];
        end
    end

    wire [7:0] host_irq_clr   = (wr_glob && bus_addr == A_IRQ)       ? bus_wdata[7:0] : 8'd0;
    wire [7:0] host_irq_force = (wr_glob && bus_addr == A_IRQ_FORCE) ? bus_wdata[7:0] : 8'd0;

    // sticky debug flags raised by host accesses
    wire [N_SM-1:0] sm_onehot    = sel_sm ? ({{(N_SM-1){1'b0}}, 1'b1} << sm_index[1:0]) : {N_SM{1'b0}};
    wire [N_SM-1:0] host_txover  = (wr && sm_off == A_SM_TXF)     ? (sm_onehot & tx_full)  : {N_SM{1'b0}};
    wire [N_SM-1:0] host_rxunder = (bus_re && sm_off == A_SM_RXF) ? (sm_onehot & (rx_empty | rx_miss)) : {N_SM{1'b0}};
    wire fdebug_wr = wr_glob && bus_addr == A_FDEBUG;

    // --------------------------------------------------------------- status
    // four bits per field whatever N_SM is; machines that do not exist read 0
    wire [N_SM+3:0] wdt_w  = {4'd0, dbg_wdt};
    wire [N_SM+3:0] txnf_w = {4'd0, ~tx_full};
    wire [N_SM+3:0] rxne_w = {4'd0, ~rx_empty};
    wire [15:0] intr = {wdt_w[3:0], irq[3:0], txnf_w[3:0], rxne_w[3:0]};
    assign host_irq    = |(intr & inte);
    assign irq_pin_en  = syscfg[SYSCFG_IRQ_PIN_EN_LSB];
    assign hostnib     = {syscfg[SYSCFG_HOSTNIB_R_LSB], syscfg[SYSCFG_HOSTNIB_W_LSB]};
    assign hostfilt    = ~syscfg[SYSCFG_HOSTFILT_OFF_LSB];
    assign fifo_status = intr[7:0];
    assign pads_out    = drv_out;
    assign pads_oe     = drv_oe;

    // ------------------------------------------- host-written global state
    // a sequenced write is taken unless one is in its first two clocks
    wire sw_target = sel_sm ? (sm_off == A_SM_CLKDIV || sm_off == A_SM_EXECCTRL ||
                               sm_off == A_SM_SHIFTCTRL || sm_off == A_SM_PINCTRL ||
                               sm_off == A_SM_EXTCTRL || sm_off == A_SM_WDT_LIMIT)
                            : (bus_addr == A_INPUT_SYNC_BYPASS || bus_addr == A_INTE ||
                               bus_addr == A_SYSCFG || bus_addr == A_PAD_OUT_INV ||
                               bus_addr == A_PAD_OE_INV || bus_addr == A_PAD_IN_INV ||
                               bus_addr == A_IMEM_DATA ||
                               bus_addr == A_CRC_POLY_A || bus_addr == A_CRC_RES_A ||
                               bus_addr == A_CRC_POLY_B || bus_addr == A_CRC_RES_B ||
                               bus_addr == A_CRC_INIT_A || bus_addr == A_CRC_INIT_B ||
                               bus_addr == A_CRC_CTRL || bus_addr == A_CODER_CTRL ||
                               bus_addr == A_PIN_MATCH || bus_addr == A_PIN_MATCH_B);
    wire sw_req_imem = !sel_sm && (bus_addr == A_IMEM_DATA);
    mimic_seq #(.N_SM(N_SM)) u_seq (
        .clk(clk), .rst_n(rst_n),
        .req(bus_we && sw_target), .req_imem(sw_req_imem), .req_addr(bus_addr), .req_data(bus_wdata),
        .imem_ptr(st_imem ? st_ptr : imem_ptr), .imem_mask(st_imem ? st_mask : imem_mask),
        .accept(sw_accept),
        .sw_setup(sw_setup), .sw_go(sw_go), .sw_addr(sw_addr), .sw_data(sw_data),
        .iw_addr(iw_addr), .iw_mask(iw_mask));
    mimic_store #(.N_SM(N_SM)) u_store (
        .clk(clk), .rst_n(rst_n),
        .h_addr(h_addr), .h_we(h_we), .h_re(h_re), .h_wdata(h_wdata), .h_rdata(h_rdata),
        .c_addr(bus_addr), .c_we(bus_we), .c_re(bus_re), .c_wdata(bus_wdata), .c_rdata(bus_rdata),
        .eng_imem(st_imem), .eng_ptr(st_ptr), .eng_mask(st_mask),
        .seq_idle(~sw_setup & ~sw_go), .seq_target(sw_target), .seq_setup(sw_setup), .seq_addr(sw_addr), .seq_data(sw_data),
        .tx_full(tx_full), .rx_empty(rx_empty | rx_held), .rx_top(f_rx_top), .rx_head(rx_head), .sm_enable(sm_enable),
        .page_val(f_page_val), .page_mask(f_page_mask), .pages_en(st_pages_en), .hold(st_hold));
    wire sw_glob_setup = sw_setup & ~sw_sel_sm;
    wire sw_glob_go    = sw_go & ~sw_sel_sm;

    mimic_cfg #(.W(16), .LATCH(LATCH)) u_sync_bypass (
        .clk(clk), .rst_n(rst_n), .d(sw_data[15:0]), .q(sync_bypass),
        .setup(sw_glob_setup & (sw_addr == A_INPUT_SYNC_BYPASS)), .go(sw_glob_go & (sw_addr == A_INPUT_SYNC_BYPASS)));
    mimic_cfg #(.W(16), .MASK(INTE_WMASK[15:0]), .LATCH(LATCH)) u_inte (
        .clk(clk), .rst_n(rst_n), .d(sw_data[15:0]), .q(inte),
        .setup(sw_glob_setup & (sw_addr == A_INTE)), .go(sw_glob_go & (sw_addr == A_INTE)));
    mimic_cfg #(.W(5), .MASK(SYSCFG_WMASK[4:0]), .LATCH(LATCH)) u_syscfg (
        .clk(clk), .rst_n(rst_n), .d(sw_data[4:0]), .q(syscfg),
        .setup(sw_glob_setup & (sw_addr == A_SYSCFG)), .go(sw_glob_go & (sw_addr == A_SYSCFG)));
    mimic_cfg #(.W(16), .LATCH(LATCH)) u_out_inv (
        .clk(clk), .rst_n(rst_n), .d(sw_data[15:0]), .q(out_inv),
        .setup(sw_glob_setup & (sw_addr == A_PAD_OUT_INV)), .go(sw_glob_go & (sw_addr == A_PAD_OUT_INV)));
    mimic_cfg #(.W(8), .LATCH(LATCH)) u_oe_inv (
        .clk(clk), .rst_n(rst_n), .d(sw_data[7:0]), .q(oe_inv),
        .setup(sw_glob_setup & (sw_addr == A_PAD_OE_INV)), .go(sw_glob_go & (sw_addr == A_PAD_OE_INV)));
    mimic_cfg #(.W(16), .LATCH(LATCH)) u_in_inv (
        .clk(clk), .rst_n(rst_n), .d(sw_data[15:0]), .q(in_inv),
        .setup(sw_glob_setup & (sw_addr == A_PAD_IN_INV)), .go(sw_glob_go & (sw_addr == A_PAD_IN_INV)));
    mimic_cfg #(.W(32), .LATCH(LATCH)) u_pin_match (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(pin_match),
        .setup(sw_glob_setup & (sw_addr == A_PIN_MATCH)), .go(sw_glob_go & (sw_addr == A_PIN_MATCH)));
    mimic_cfg #(.W(32), .LATCH(LATCH)) u_pin_match_b (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(pin_match_b),
        .setup(sw_glob_setup & (sw_addr == A_PIN_MATCH_B)), .go(sw_glob_go & (sw_addr == A_PIN_MATCH_B)));
    // line coder settings, shared by the machines' coders
    mimic_cfg #(.W(12), .LATCH(LATCH)) u_cod_ctrl (
        .clk(clk), .rst_n(rst_n), .d(sw_data[11:0]), .q(cod_ctrl),
        .setup(sw_glob_setup & (sw_addr == A_CODER_CTRL)), .go(sw_glob_go & (sw_addr == A_CODER_CTRL)));

    // --------------------------------------------------- Manchester receiver
    wire mrx_on = cod_manch & cod_ctrl[CODER_PAIR_EN_LSB];
    reg [1:0] mrx_clock;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) mrx_clock <= 2'd0;
        else if (wr_glob && bus_addr == A_MRX_CLOCK && !mrx_on)
            // Only the exact word 2 selects tracking. Other writes use bit zero.
            mrx_clock <= {bus_wdata == 32'd2, bus_wdata[0]};
    end
    mimic_mrx #(.SUPPORT_48(1)) u_mrx (
        .clk(clk), .rst_n(rst_n), .on(mrx_on), .rate48(mrx_clock),
        .line(raw_in[cod_pair[3:0]]), .line_s(sync1[cod_pair[3:0]]),
        .take(mrx_take[0]),
        .valid(mrx_valid), .bit_o(mrx_bit), .frame(mrx_frame));

    // -------------------------------------------------------------- CRC unit
    // Only the control writes need steering. Each lane already ignores all
    // shifts except those of its owner. Both receive the same bank writes.
    wire [31:0] crc_value, crc_ctrl_rd, aux_value, aux_ctrl_rd;
    wire [N_SM*3-1:0] route_mask;
    wire [N_SM-1:0] en_write;
    genvar lane;
    generate
        for (lane = 0; lane < N_SM; lane = lane + 1) begin : g_route
            assign route_mask[3*lane +: 3] = {3{crc_route[lane]}};
            assign en_write[lane] = f_vpin_mask[3*lane];
        end
    endgenerate
    // A write on the same edge as an EN command must not strand an owner.
    always @(posedge clk or negedge rst_n)
        if (!rst_n)
            crc_route <= {N_SM{1'b0}};
        else if (h_we && h_addr == A_CRC_ROUTE &&
                 !crc_ctrl_rd[16] && !aux_ctrl_rd[16] && !(|en_write))
            crc_route <= h_wdata[N_SM-1:0];

    mimic_crc #(.N_SM(N_SM), .LATCH(LATCH)) u_crc (
        .clk(clk), .rst_n(rst_n),
        .sw_setup(sw_glob_setup), .sw_go(sw_glob_go), .sw_addr(sw_addr), .sw_data(sw_data),
        .vpin_val(f_vpin_val), .vpin_mask(f_vpin_mask & ~route_mask),
        .step(crc_step), .step_bit(crc_step_bit), .sent(crc_sent),
        .send(crc_send), .send_bit(crc_send_bit), .ok(crc_ok),
        .value(crc_value), .ctrl_rd(crc_ctrl_rd));

    mimic_crc #(.N_SM(N_SM), .LATCH(LATCH)) u_aux_crc (
        .clk(clk), .rst_n(rst_n),
        .sw_setup(sw_glob_setup), .sw_go(sw_glob_go), .sw_addr(sw_addr), .sw_data(sw_data),
        .vpin_val(f_vpin_val), .vpin_mask(f_vpin_mask & route_mask),
        .step(crc_step), .step_bit(crc_step_bit), .sent(crc_sent),
        .send(aux_send), .send_bit(aux_send_bit), .ok(aux_ok),
        .value(aux_value), .ctrl_rd(aux_ctrl_rd));

    // ------------------------------------------------------------- registers
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sm_enable <= {N_SM{1'b0}};
            irq <= 8'd0;
            dbg_rxstall <= 0;  dbg_rxunder <= 0;  dbg_txover <= 0;
            dbg_txstall <= 0;  dbg_wdt <= 0;
            pad_out <= 16'd0;  pad_oe <= 8'd0;
            sync0 <= 16'd0;  sync1 <= 16'd0;
            imem_ptr <= 5'd0;
            imem_mask <= {N_SM{1'b1}};
        end else begin
            sync0 <= raw_in;
            sync1 <= sync0;
            pad_out <= pad_out_n;
            pad_oe  <= pad_oe_n;
            irq <= (irq & ~(irq_clr_all | host_irq_clr)) | irq_set_all | host_irq_force; // Set wins.

            dbg_rxstall <= (dbg_rxstall & ~(fdebug_wr ? bus_wdata[FDEBUG_RXSTALL_LSB +: N_SM] : {N_SM{1'b0}})) | sm_rxstall;
            dbg_rxunder <= (dbg_rxunder & ~(fdebug_wr ? bus_wdata[FDEBUG_RXUNDER_LSB +: N_SM] : {N_SM{1'b0}})) | host_rxunder;
            dbg_txover  <= (dbg_txover  & ~(fdebug_wr ? bus_wdata[FDEBUG_TXOVER_LSB  +: N_SM] : {N_SM{1'b0}})) | host_txover;
            dbg_txstall <= (dbg_txstall & ~(fdebug_wr ? bus_wdata[FDEBUG_TXSTALL_LSB +: N_SM] : {N_SM{1'b0}})) | sm_txstall;
            dbg_wdt     <= (dbg_wdt     & ~(fdebug_wr ? bus_wdata[FDEBUG_WDT_LSB     +: N_SM] : {N_SM{1'b0}})) | sm_wdt_fire;

            if (wr_glob) begin
                case (bus_addr)
                    A_CTRL:              sm_enable <= bus_wdata[N_SM-1:0];
                    A_IMEM_PTR: begin
                        imem_ptr  <= bus_wdata[4:0];
                        imem_mask <= bus_wdata[IMEM_PTR_MASK_LSB +: N_SM];
                    end
                    default: ;
                endcase
            end

            if (sw_accept && sw_req_imem && !st_imem)
                imem_ptr <= imem_ptr + 1'b1;
        end
    end

    // ------------------------------------------------------------- read mux
    reg [31:0] fstat, flevel;
    integer q;
    always @* begin
        fstat = 32'd0;
        flevel = 32'd0;
        for (q = 0; q < N_SM; q = q + 1) begin
            fstat[FSTAT_RXFULL_LSB + q]  = rx_full[q];
            fstat[FSTAT_RXEMPTY_LSB + q] = rx_empty[q];
            fstat[FSTAT_TXFULL_LSB + q]  = tx_full[q];
            fstat[FSTAT_TXEMPTY_LSB + q] = tx_empty[q];
            flevel[8*q +: 4]     = f_tx_level[4*q +: 4];
            flevel[8*q + 4 +: 4] = f_rx_level[4*q +: 4];
        end
    end

    wire [6:0] imem_size_w = IMEM_SIZE;
    wire [3:0] n_sm_w      = N_SM;
    wire [5:0] fifo_depth_w = 6'd1 << FIFO_LOG2;

    always @* begin
        bus_rdata = 32'd0;
        if (rd_sel_sm) begin
            bus_rdata = f_rdata[32*rd_index[1:0] +: 32];
        end else begin
            case (h_addr)
                A_CTRL:              bus_rdata[N_SM-1:0] = sm_enable;
                A_FSTAT:             bus_rdata = fstat;
                A_FDEBUG: begin
                    bus_rdata[FDEBUG_RXSTALL_LSB +: N_SM] = dbg_rxstall;
                    bus_rdata[FDEBUG_RXUNDER_LSB +: N_SM] = dbg_rxunder;
                    bus_rdata[FDEBUG_TXOVER_LSB  +: N_SM] = dbg_txover;
                    bus_rdata[FDEBUG_TXSTALL_LSB +: N_SM] = dbg_txstall;
                    bus_rdata[FDEBUG_WDT_LSB     +: N_SM] = dbg_wdt;
                end
                A_FLEVEL:            bus_rdata = flevel;
                A_IRQ:               bus_rdata = {24'd0, irq};
                A_INPUT_SYNC_BYPASS: bus_rdata = {16'd0, sync_bypass};
                A_DBG_PADOUT:        bus_rdata = {16'd0, pad_out};
                A_DBG_PADOE:         bus_rdata = {24'd0, pad_oe};
                A_DBG_CFGINFO:       bus_rdata = {VERSION, 1'b0, imem_size_w, 4'd0, n_sm_w,
                                                  2'd0, fifo_depth_w};
                A_INTR:              bus_rdata = {16'd0, intr};
                A_INTE:              bus_rdata = {16'd0, inte};
                A_SYSCFG:            bus_rdata = {27'd0, syscfg};
                A_PAD_OUT_INV:       bus_rdata = {16'd0, out_inv};
                A_PAD_OE_INV:        bus_rdata = {24'd0, oe_inv};
                A_PAD_IN_INV:        bus_rdata = {16'd0, in_inv};
                A_PIN_MATCH:         bus_rdata = pin_match;
                A_PIN_MATCH_B:       bus_rdata = pin_match_b;
                A_MRX_CLOCK:         bus_rdata = {30'd0, mrx_clock};
                A_PIO_COMPAT:        bus_rdata = {24'd0, pio_compat};
                A_PINS:              bus_rdata = pins;
                A_CRC_CTRL:          bus_rdata = crc_ctrl_rd;
                A_CRC_REG:           bus_rdata = crc_value;
                A_CRC_ROUTE:         bus_rdata = |crc_route ? {13'd0, aux_ctrl_rd[18:16], {(16-N_SM){1'b0}}, crc_route} : 32'd0;
                A_CRC_AUX:           bus_rdata = |crc_route ? aux_value : 32'd0;
                A_CODER_CTRL:        bus_rdata = {20'd0, cod_ctrl};
                A_ID:                bus_rdata = ID_VALUE;
                A_IMEM_PTR: begin
                    bus_rdata[4:0] = imem_ptr;
                    bus_rdata[IMEM_PTR_MASK_LSB +: N_SM] = imem_mask;
                end
                default:             bus_rdata = 32'd0;
            endcase
        end
    end

    // Reset preserves old images, including writes to formerly unused bits.
    // Capture only enabled EXECCTRL writes on the same edge as the FF variant
    // of mimic_cfg. Disabling also discards these fields on every machine.
    // Only a direct host transaction may enable features. A replay of a
    // pending sequencer write must never interpret idle inputs as a command.
    wire wr_compat = h_we && (h_addr == A_PIO_COMPAT);
    always @(posedge clk or negedge rst_n)
        if (!rst_n)         pio_compat <= 8'd0;
        else if (wr_compat) pio_compat <= h_wdata[7:0] & PIO_COMPAT_WMASK[7:0];

    // Optional input stage after synchronization. A SET followed by INs
    // on the same pin now sees the new level after two clocks with the
    // synchronizer bypassed and four otherwise. Keep sampling while off.
    // The dedicated Manchester receiver has its own timing and taps.
    always @(posedge clk or negedge rst_n)
        if (!rst_n) input_stage <= 16'd0;
        else        input_stage <= sampled;

    generate
        for (g = 0; g < N_SM; g = g + 1) begin : g_output_mode
            reg [6:0] mode;
            always @(posedge clk or negedge rst_n)
                if (!rst_n)
                    mode <= 7'd0;
                else if (!pio_compat[PIO_COMPAT_OUTPUTS_LSB] ||
                         (wr_compat && !h_wdata[PIO_COMPAT_OUTPUTS_LSB]))
                    mode <= 7'd0;
                else if (sw_setup && sw_sel_sm && (sw_index == g) && (sw_off == A_SM_EXECCTRL))
                    mode <= sw_data[23:17];
            assign output_modes[7*g +: 7] = mode;
        end
    endgenerate
endmodule

`default_nettype wire
