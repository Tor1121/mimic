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
    parameter IMEM_LATCH = 1         // instruction memory from latches (1) or flip-flops (0)
) (
    input  wire        clk,
    input  wire        rst_n,

    input  wire [6:0]  bus_addr,
    input  wire        bus_we,
    input  wire        bus_re,
    input  wire [31:0] bus_wdata,
    output reg  [31:0] bus_rdata,

    input  wire [15:0] pads_in,      // {ui_in[7:0], uio_in[7:0]}
    output wire [15:0] pads_out,     // {uo_out[7:0], uio_out[7:0]}
    output wire [7:0]  pads_oe,      // uio_oe[7:0]

    output wire        host_irq,
    output wire        irq_pin_en,
    output wire [7:0]  fifo_status,  // {TX not full [3:0], RX not empty [3:0]}
    output wire [3*N_SM-1:0] hostw   // per machine: {read top bytes, FIFO access width code}
);
    `include "mimic_regs.vh"

    localparam IMEM_SIZE = 32;       // instruction words per machine

    // ------------------------------------------------------ global registers
    reg [N_SM-1:0] sm_enable;
    reg [7:0]      irq;
    reg [N_SM-1:0] dbg_rxstall, dbg_rxunder, dbg_txover, dbg_txstall, dbg_wdt;
    reg [15:0]     inte;
    reg [1:0]      syscfg;
    reg [15:0]     sync_bypass;
    reg [15:0]     out_inv, in_inv;   // pad overrides
    reg [7:0]      oe_inv;
    reg [15:0]     pad_out;
    reg [7:0]      pad_oe;
    reg [15:0]     sync0, sync1;
    // Instruction memory: one 32-word memory per machine. The host writes a
    // word to any set of them at once (imem_mask). A write passes through a
    // small sequencer so that the word, its address and the machine mask are
    // held still for a whole clock before and after the clock in which the
    // memory takes them (iw_go). That is what lets the storage be latches:
    // the enable of a latch is a decode of signals that do not move, gated by
    // one flip-flop output that rises and falls once.
    reg [4:0]      imem_ptr;
    reg [N_SM-1:0] imem_mask;
    reg            iw_setup, iw_go;
    reg [4:0]      iw_addr;
    reg [15:0]     iw_data;
    reg [N_SM-1:0] iw_mask;

    // --------------------------------------------------------- address decode
    wire [6:0]  sm_rel   = bus_addr - A_SM_BASE;
    wire [2:0]  sm_index = sm_rel[6:4];
    wire [3:0]  sm_off   = sm_rel[3:0];
    wire        sel_sm   = (bus_addr >= A_SM_BASE) && (sm_index < N_SM);
    wire        wr       = bus_we;
    wire        wr_glob  = bus_we & ~sel_sm;

    // ----------------------------------------------------------- pin vector
    wire        loopback = syscfg[SYSCFG_LOOPBACK_LSB];
    // in loopback every pad reads what the chip drives; an undriven
    // bidirectional pad reads 1, like a wire with a pull-up
    wire [15:0] drv_out = pad_out ^ out_inv;
    wire [7:0]  drv_oe  = pad_oe ^ oe_inv;
    wire [15:0] raw_in = (loopback ? {drv_out[15:8], (drv_out[7:0] & drv_oe) | ~drv_oe}
                                   : pads_in) ^ in_inv;
    wire [15:0] phys   = (sync1 & ~sync_bypass) | (raw_in & sync_bypass);
    wire [31:0] pins   = {8'd0, irq, phys};

    // --------------------------------------------------------- state machines
    // Per-machine results are collected in flat vectors, machine g in slice g.
    wire [N_SM*16-1:0] f_pins_val, f_pins_mask;
    wire [N_SM*8-1:0]  f_dirs_val, f_dirs_mask;
    wire [N_SM*8-1:0]  f_irq_set, f_irq_clr;
    wire [N_SM*4-1:0]  f_tx_level, f_rx_level;
    wire [N_SM*32-1:0] f_rdata;
    wire [N_SM-1:0] sm_txstall, sm_rxstall, sm_wdt_fire;
    wire [N_SM-1:0] tx_empty, tx_full, rx_empty, rx_full;

    wire [N_SM-1:0] ctrl_restart     = (wr_glob && bus_addr == A_CTRL)
                                       ? bus_wdata[CTRL_SM_RESTART_LSB +: N_SM] : {N_SM{1'b0}};
    wire [N_SM-1:0] ctrl_div_restart = (wr_glob && bus_addr == A_CTRL)
                                       ? bus_wdata[CTRL_CLKDIV_RESTART_LSB +: N_SM] : {N_SM{1'b0}};

    genvar g;
    generate
        for (g = 0; g < N_SM; g = g + 1) begin : g_sm
            // configuration registers of this machine
            reg [31:0] r_clkdiv, r_execctrl, r_shiftctrl, r_pinctrl, r_extctrl;

            wire        mine      = sel_sm && (sm_index == g);
            wire        force_v   = wr && mine && (sm_off == A_SM_INSTR);
            wire        host_push = wr && mine && (sm_off == A_SM_TXF);
            wire        host_pop  = bus_re && mine && (sm_off == A_SM_RXF);
            wire        flush     = wr && mine && (sm_off == A_SM_SHIFTCTRL)
                                    && (bus_wdata[31:30] != r_shiftctrl[31:30]);
            wire        sm_pop, sm_push, exec_stalled;
            wire [31:0] sm_push_data, tx_rdata, rx_rdata;
            wire [31:0] pv, pm, dv, dm, d_x, d_y, d_isr, d_osr, d_state;
            wire [15:0] cur_instr;
            wire [4:0]  pc;
            wire [3:0]  txl, rxl;

            always @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    r_clkdiv    <= CLKDIV_RESET;
                    r_execctrl  <= EXECCTRL_RESET;
                    r_shiftctrl <= SHIFTCTRL_RESET;
                    r_pinctrl   <= PINCTRL_RESET;
                    r_extctrl   <= EXTCTRL_RESET;
                end else if (wr && mine) begin
                    case (sm_off)
                        A_SM_CLKDIV:    r_clkdiv    <= bus_wdata & CLKDIV_WMASK;
                        A_SM_EXECCTRL:  r_execctrl  <= bus_wdata & EXECCTRL_WMASK;
                        A_SM_SHIFTCTRL: r_shiftctrl <= bus_wdata & SHIFTCTRL_WMASK;
                        A_SM_PINCTRL:   r_pinctrl   <= bus_wdata;
                        A_SM_EXTCTRL:   r_extctrl   <= bus_wdata & EXTCTRL_WMASK;
                        default: ;
                    endcase
                end
            end

            // this machine's instruction memory
            wire [16*IMEM_SIZE-1:0] mem;
            genvar w;
            for (w = 0; w < IMEM_SIZE; w = w + 1) begin : g_word
                reg [15:0] q;
                if (IMEM_LATCH) begin : g_latch
                    wire gate = iw_go & iw_mask[g] & (iw_addr == w);
                    /* verilator lint_off LATCH */
                    always @* begin
                        if (!rst_n)
                            q = 16'd0;
                        else if (gate)
                            q = iw_data;
                    end
                    /* verilator lint_on LATCH */
                end else begin : g_flop
                    always @(posedge clk or negedge rst_n) begin
                        if (!rst_n)
                            q <= 16'd0;
                        else if (iw_setup && iw_mask[g] && iw_addr == w)
                            q <= iw_data;
                    end
                end
                assign mem[16*w +: 16] = q;
            end
            wire [15:0] mem_instr = mem[16*pc +: 16];
            assign hostw[3*g +: 3] = r_extctrl[EXTCTRL_HOSTW_LSB +: 3];

            mimic_fifo #(.DEPTH_LOG2(FIFO_LOG2)) u_fifo (
                .clk(clk), .rst_n(rst_n), .flush(flush),
                .join_tx(r_shiftctrl[SHIFTCTRL_FJOIN_TX_LSB]),
                .join_rx(r_shiftctrl[SHIFTCTRL_FJOIN_RX_LSB]),
                .tx_push(host_push), .tx_wdata(bus_wdata), .tx_pop(sm_pop),
                .tx_rdata(tx_rdata), .tx_empty(tx_empty[g]), .tx_full(tx_full[g]),
                .tx_level(txl),
                .rx_push(sm_push), .rx_wdata(sm_push_data), .rx_pop(host_pop),
                .rx_rdata(rx_rdata), .rx_empty(rx_empty[g]), .rx_full(rx_full[g]),
                .rx_level(rxl)
            );

            mimic_sm #(.SM_ID(g)) u_sm (
                .clk(clk), .rst_n(rst_n),
                .en(sm_enable[g]),
                .restart(ctrl_restart[g]),
                .clkdiv_restart(ctrl_div_restart[g]),
                .force_valid(force_v), .force_instr(bus_wdata[15:0]),
                .cfg_clkdiv(r_clkdiv), .cfg_execctrl(r_execctrl),
                .cfg_shiftctrl(r_shiftctrl), .cfg_pinctrl(r_pinctrl),
                .cfg_extctrl(r_extctrl),
                .pc_o(pc), .mem_instr(mem_instr),
                .pins(pins), .irq(irq),
                .tx_empty(tx_empty[g]), .tx_data(tx_rdata), .tx_level(txl),
                .tx_pop(sm_pop),
                .rx_full(rx_full[g]), .rx_level(rxl),
                .rx_push(sm_push), .rx_data(sm_push_data),
                .pins_val(pv), .pins_mask(pm), .dirs_val(dv), .dirs_mask(dm),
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
                case (sm_off)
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
    wire [N_SM-1:0] host_rxunder = (bus_re && sm_off == A_SM_RXF) ? (sm_onehot & rx_empty) : {N_SM{1'b0}};
    wire fdebug_wr = wr_glob && bus_addr == A_FDEBUG;

    // --------------------------------------------------------------- status
    // four bits per field whatever N_SM is; machines that do not exist read 0
    wire [N_SM+3:0] wdt_w  = {4'd0, dbg_wdt};
    wire [N_SM+3:0] txnf_w = {4'd0, ~tx_full};
    wire [N_SM+3:0] rxne_w = {4'd0, ~rx_empty};
    wire [15:0] intr = {wdt_w[3:0], irq[3:0], txnf_w[3:0], rxne_w[3:0]};
    assign host_irq    = |(intr & inte);
    assign irq_pin_en  = syscfg[SYSCFG_IRQ_PIN_EN_LSB];
    assign fifo_status = intr[7:0];
    assign pads_out    = drv_out;
    assign pads_oe     = drv_oe;

    // a write is taken unless the sequencer is in the two clocks after one
    wire iw_accept = wr_glob && bus_addr == A_IMEM_DATA && !iw_setup && !iw_go;

    // ------------------------------------------------------------- registers
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sm_enable <= {N_SM{1'b0}};
            irq <= 8'd0;
            dbg_rxstall <= 0;  dbg_rxunder <= 0;  dbg_txover <= 0;
            dbg_txstall <= 0;  dbg_wdt <= 0;
            inte <= 16'd0;  syscfg <= 2'd0;  sync_bypass <= 16'd0;
            out_inv <= 16'd0;  oe_inv <= 8'd0;  in_inv <= 16'd0;
            pad_out <= 16'd0;  pad_oe <= 8'd0;
            sync0 <= 16'd0;  sync1 <= 16'd0;
            imem_ptr <= 5'd0;
            imem_mask <= {N_SM{1'b1}};
            iw_setup <= 1'b0;  iw_go <= 1'b0;
            iw_addr <= 5'd0;  iw_data <= 16'd0;  iw_mask <= {N_SM{1'b0}};
        end else begin
            sync0 <= raw_in;
            sync1 <= sync0;
            pad_out <= pad_out_n;
            pad_oe  <= pad_oe_n;

            // a set wins over a clear in the same cycle
            irq <= (irq & ~(irq_clr_all | host_irq_clr)) | irq_set_all | host_irq_force;

            dbg_rxstall <= (dbg_rxstall & ~(fdebug_wr ? bus_wdata[FDEBUG_RXSTALL_LSB +: N_SM] : {N_SM{1'b0}})) | sm_rxstall;
            dbg_rxunder <= (dbg_rxunder & ~(fdebug_wr ? bus_wdata[FDEBUG_RXUNDER_LSB +: N_SM] : {N_SM{1'b0}})) | host_rxunder;
            dbg_txover  <= (dbg_txover  & ~(fdebug_wr ? bus_wdata[FDEBUG_TXOVER_LSB  +: N_SM] : {N_SM{1'b0}})) | host_txover;
            dbg_txstall <= (dbg_txstall & ~(fdebug_wr ? bus_wdata[FDEBUG_TXSTALL_LSB +: N_SM] : {N_SM{1'b0}})) | sm_txstall;
            dbg_wdt     <= (dbg_wdt     & ~(fdebug_wr ? bus_wdata[FDEBUG_WDT_LSB     +: N_SM] : {N_SM{1'b0}})) | sm_wdt_fire;

            if (wr_glob) begin
                case (bus_addr)
                    A_CTRL:              sm_enable <= bus_wdata[N_SM-1:0];
                    A_INPUT_SYNC_BYPASS: sync_bypass <= bus_wdata[15:0];
                    A_INTE:              inte <= bus_wdata[15:0] & INTE_WMASK[15:0];
                    A_SYSCFG:            syscfg <= bus_wdata[1:0] & SYSCFG_WMASK[1:0];
                    A_PAD_OUT_INV:       out_inv <= bus_wdata[15:0];
                    A_PAD_OE_INV:        oe_inv <= bus_wdata[7:0];
                    A_PAD_IN_INV:        in_inv <= bus_wdata[15:0];
                    A_IMEM_PTR: begin
                        imem_ptr  <= bus_wdata[4:0];
                        imem_mask <= bus_wdata[IMEM_PTR_MASK_LSB +: N_SM];
                    end
                    default: ;
                endcase
            end

            iw_setup <= iw_accept;
            iw_go    <= iw_setup;
            if (iw_accept) begin
                iw_addr  <= imem_ptr;
                iw_data  <= bus_wdata[15:0];
                iw_mask  <= imem_mask;
                imem_ptr <= imem_ptr + 1'b1;
            end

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
        if (sel_sm) begin
            bus_rdata = f_rdata[32*sm_index[1:0] +: 32];
        end else begin
            case (bus_addr)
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
                A_SYSCFG:            bus_rdata = {30'd0, syscfg};
                A_PAD_OUT_INV:       bus_rdata = {16'd0, out_inv};
                A_PAD_OE_INV:        bus_rdata = {24'd0, oe_inv};
                A_PAD_IN_INV:        bus_rdata = {16'd0, in_inv};
                A_PINS:              bus_rdata = pins;
                A_ID:                bus_rdata = ID_VALUE;
                A_IMEM_PTR: begin
                    bus_rdata[4:0] = imem_ptr;
                    bus_rdata[IMEM_PTR_MASK_LSB +: N_SM] = imem_mask;
                end
                default:             bus_rdata = 32'd0;
            endcase
        end
    end

endmodule

`default_nettype wire
