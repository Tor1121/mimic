// SPDX-License-Identifier: Apache-2.0
//
// mimic_store: two banks of 1,024 words of 16 bits beside the machines, and
// an engine that uses it. A STUDY (docs/store-study.md).
//
// The store has no path of its own into a machine. It sits on the register
// bus between the host and the rest of the core: every clock the core gets
// one access, the host's if there is one, otherwise the engine's. What the
// engine does is what a host could have done:
//
//   a page swap    32 writes of IMEM_DATA with the machine held, then
//                  `jmp 0` through SM_INSTR
//   a stream out   writes of a machine's TXF while it has room
//   a stream in    reads of a machine's RXF while it holds a word
//   a look-up      a read of a machine's RXF, whose word is an address, and
//                  a write of the store's word there to that machine's TXF
//   a write        with STREAM_RX bit 26 (WRITES) beside the look-up: a
//                  pushed word with its bit 26 set is no question. Its bits
//                  15..0 are written to the store at the address in bits
//                  25..16: a write of STORE_PTR and one of STORE_DATA
//
// A WRITE OF THE HOST'S THAT THE SEQUENCER REFUSES IS MADE AGAIN. The
// engine's page words go through the core's write sequencer, as the host's
// writes to the configuration registers and the program memories do, and
// the sequencer refuses a write in the two clocks after it has taken one.
// A write of the host's that arrives in those clocks waits here (`wait_q`):
// the engine gets no access, and in the first clock the sequencer is free
// the write is put on the bus again, with what is on the host's address and
// data lines. The SPI port holds them for many clocks after a write; the
// wait is two clocks at the most. A new access by the host takes the
// waiting write's place. Only a page word makes a write wait (`ew`): a
// write of the host's that follows another of its own within two clocks,
// which the SPI port cannot produce, is refused as before, so that a chip
// whose store is left alone is the chip without one, clock for clock.
//
// The reference is sw/mimic/store.py, and this file follows it step by
// step: one block works out the next state in the order the model does.
// The lockstep test compares the two after every clock.
//
// The memory is the process's macro RM_IHPSG13_1P_1024x32_c2_bm_bist when
// MIMIC_SRAM_MACRO is defined, and an array that behaves like it otherwise
// (simulation, the FPGA).

`default_nettype none

module mimic_store #(
    parameter N_SM = 4
) (
    input  wire               clk,
    input  wire               rst_n,
    // the host's side of the bus
    input  wire [6:0]         h_addr,
    input  wire               h_we,
    input  wire               h_re,
    input  wire [31:0]        h_wdata,
    output reg  [31:0]        h_rdata,
    // the core's side
    output reg  [6:0]         c_addr,
    output reg                c_we,
    output reg                c_re,
    output reg  [31:0]        c_wdata,
    input  wire [31:0]        c_rdata,
    // the engine's write of a program word carries its own place
    output wire               eng_imem,
    output wire [4:0]         eng_ptr,
    output wire [N_SM-1:0]    eng_mask,
    // what the engine has to know about the core
    input  wire               seq_idle,     // the write sequencer would take a write
    input  wire               seq_target,   // the access on the bus is to something behind the sequencer
    input  wire               seq_setup,    // a sequenced write is in its set-up clock ...
    input  wire [6:0]         seq_addr,     // ... to this register ...
    input  wire [31:0]        seq_data,     // ... with this value
    input  wire [N_SM-1:0]    tx_full,
    input  wire [N_SM-1:0]    rx_empty,
    input  wire [N_SM-1:0]    rx_top,       // EXTCTRL.HOSTRX_TOP
    input  wire [N_SM*32-1:0] rx_head,      // the word at the head of each RX queue
    input  wire [N_SM-1:0]    sm_enable,    // as the host wrote it
    // pages
    input  wire [N_SM*5-1:0]  page_val,     // a machine's write to pins 27..31 ...
    input  wire [N_SM*5-1:0]  page_mask,    // ... and which of them it wrote
    output reg  [N_SM-1:0]    pages_en,     // EXTCTRL bit 29
    output reg  [N_SM-1:0]    hold          // machines held for a swap
);
    `include "mimic_regs.vh"
    localparam [2:0] F_NONE = 3'd0, F_AHEAD = 3'd1, F_PAGE = 3'd2, F_TX = 3'd3, F_LOOK = 3'd4;
    localparam [2:0] E_NONE = 3'd0, E_WORD = 3'd1, E_JUMP = 3'd2, E_TX = 3'd3, E_RX = 3'd4, E_LOOK = 3'd5;

    // ---------------------------------------------------------------- state
    reg [3:0]        bank;                // {page, RX or look-up, TX, host}
    reg [9:0]        ptr;
    reg              refill;
    reg [15:0]       ahead_q, pg_data_q, tx_word_q, rx_word, ans_q;
    reg [2:0]        last_rd;                 // whose word the memory is giving out in this clock
    reg [N_SM*5-1:0] page_pins, pend_page;
    reg [N_SM-1:0]   pend;
    reg              pg_busy, pg_have, pg_jump, fair_pages;
    reg [1:0]        pg_sm;
    reg [4:0]        pg_page;
    reg [5:0]        pg_word;
    reg [9:0]        tx_addr, tx_end, rx_addr, rx_end;
    reg [1:0]        tx_sm, rx_sm;
    reg              tx_run, tx_have, rx_run, rx_have;
    // A wide TX entry uses two consecutive store addresses, low half
    // first. Both endpoints have the same parity, even across wrap.
    // Hold the pointer at the upper half until the FIFO takes the pair.
    reg              tx_wide;
    reg [15:0]       tx_low;
    wire             tx_high = tx_wide && (tx_addr[0] != tx_end[0]);
    // STREAM_RX bit 30 sends the word at each pushed address to TX.
    // With bit 27 the low address bit chooses a byte in that word.
    reg              rx_look, rx_bytes;
    // In word lookup mode, bit 26 lets a push request a write.
    // Bit 26 of the pushed word selects a write of [15:0] at [25:16].
    reg              rx_poke, rx_wr;          // switched on; the word in hand is such a write
    reg              ans_have, ans_odd;       // an answer on its way; the half it is
    wire [N_SM-1:0] higher = ({N_SM{1'b1}} << pg_sm) << 1;
    // the memory gives a word out in the clock after it was asked for
    wire [31:0] both;
    wire        m_bank, bank_addr, bank_write;
    wire [15:0] m_dout;
    wire [15:0] ahead   = (last_rd == F_AHEAD) ? m_dout : ahead_q;
    wire [15:0] pg_data = (last_rd == F_PAGE)  ? m_dout : pg_data_q;
    wire [15:0] tx_word = (last_rd == F_TX)    ? m_dout : tx_word_q;
    wire [15:0] ans     = (last_rd == F_LOOK)  ? m_dout : ans_q;

    wire window = (h_addr >= A_STORE_PTR) && (h_addr <= A_STREAM_RX);
    reg  wait_q;                              // a write of the host's waits for the sequencer
    reg [1:0] ew;                             // the sequencer is busy with a page word: {its second clock, its first}
    wire mine  = window || h_addr == A_PAGE_ORDER || bank_addr;
    wire own   = (h_we | h_re) && (window || bank_addr);
    wire waiting = wait_q && !(h_we | h_re);  // (a new access by the host takes its place)
    wire again = waiting && seq_idle;         // the waiting write is made again in this clock
    wire h_bus = ((h_we | h_re) && !own) || waiting;
    wire h_mem_wr = own && h_we && (h_addr == A_STORE_DATA);
    wire load_tx = own && h_we && (h_addr == A_STREAM_TX);

    // the memory's port: the host's write, its read-ahead, then the engine
    wire f_ahead = !h_mem_wr && refill;
    wire f_page  = !h_mem_wr && !f_ahead && pg_busy && !pg_have && (pg_word < 6'd32);
    wire f_rx    = !h_mem_wr && !f_ahead && !f_page && rx_have && (!rx_look || rx_wr);
    wire f_look  = !h_mem_wr && !f_ahead && !f_page && rx_have && rx_look && !rx_wr && !ans_have;
    wire f_tx    = !h_mem_wr && !f_ahead && !f_page && !f_rx && !f_look && tx_run && !tx_have
                    && (tx_wide || tx_addr != tx_end);

    wire [9:0] rx_left = rx_end - rx_addr;
    wire rx_can = rx_run && (rx_look ? !rx_have                       // one question at a time
                                     : rx_have ? (f_rx && rx_left >= 10'd2) : (rx_left >= 10'd1));

    // the bus: the host's access, or one of the engine's
    reg [2:0] eng;
    always @* begin
        eng = E_NONE;
        if (!h_bus && !(own && bank_addr)) begin  // retain the host's bus priority
            if (pg_busy && pg_have && seq_idle)                                  eng = E_WORD;
            else if (pg_busy && pg_word == 6'd32 && !pg_jump && seq_idle)        eng = E_JUMP;
            else if (tx_have && !tx_full[tx_sm])                                 eng = E_TX;
            else if (ans_have && !tx_full[rx_sm])                                eng = E_LOOK;
            else if (rx_can && !rx_empty[rx_sm])                                 eng = E_RX;
        end
    end
    wire [6:0] a_pg_instr = {3'd2 + {1'b0, pg_sm}, A_SM_INSTR};       // 0x20 + 0x10 * machine + offset
    wire [6:0] a_tx_txf   = {3'd2 + {1'b0, tx_sm}, A_SM_TXF};       // 0x20 + 0x10 * machine + offset
    wire [6:0] a_rx_rxf   = {3'd2 + {1'b0, rx_sm}, A_SM_RXF};       // 0x20 + 0x10 * machine + offset
    wire [6:0] a_rx_txf   = {3'd2 + {1'b0, rx_sm}, A_SM_TXF};       // the answer of a look-up goes to the asking machine
    always @* begin
        c_addr = h_addr;  c_we = (h_we & ~own) | again;  c_re = h_re & ~own;  c_wdata = h_wdata;
        case (eng)
            E_WORD: begin c_addr = A_IMEM_DATA;  c_we = 1'b1;  c_wdata = {16'd0, pg_data}; end
            E_JUMP: begin c_addr = a_pg_instr;   c_we = 1'b1;  c_wdata = 32'd0; end
            E_TX:   begin c_addr = a_tx_txf;     c_we = 1'b1;  c_wdata = {tx_word, tx_wide ? tx_low : tx_word}; end
            E_RX:   begin c_addr = a_rx_rxf;     c_re = 1'b1; end
            E_LOOK: begin c_addr = a_rx_txf;     c_we = 1'b1;
                          c_wdata = rx_bytes ? {24'd0, ans_odd ? ans[15:8] : ans[7:0]} : {ans, ans}; end
            default: ;
        endcase
    end
    assign eng_imem = (eng == E_WORD);
    assign eng_ptr  = pg_word[4:0];
    assign eng_mask = {{(N_SM-1){1'b0}}, 1'b1} << pg_sm;

    // Read data follows the host's address even when the engine has the bus.
    always @* begin
        h_rdata = c_rdata;
        if (mine) begin
            case (h_addr)
                A_PAGE_ORDER: h_rdata = fair_pages ? 32'd1 : c_rdata;
                A_STORE_BANK: h_rdata = {28'd0, bank};
                A_STORE_PTR:  h_rdata = {22'd0, ptr};
                A_STORE_DATA: h_rdata = {16'd0, ahead};
                A_PAGE_LOAD:  h_rdata = {{(32-N_SM){1'b0}}, pend | hold};
                A_STREAM_TX:  h_rdata = {tx_run, 1'b0, tx_sm, tx_wide, 1'b0, tx_end, 6'd0, tx_addr};
                default:      h_rdata = {rx_run, rx_look, rx_sm, rx_bytes, rx_poke, rx_end, 6'd0, rx_addr};
            endcase
        end
    end

    // --------------------------------------------------------------- memory
    wire        m_wen  = h_mem_wr | f_rx;
    wire        m_ren  = f_ahead | f_page | f_tx | f_look;
    wire [9:0]  look_addr = rx_bytes ? rx_word[10:1] : rx_word[9:0];
    wire [9:0]  m_addr = h_mem_wr ? ptr : f_ahead ? ptr : f_page ? {pg_page, pg_word[4:0]} : f_rx ? rx_addr :
                         f_look ? look_addr : tx_addr;
    wire [15:0] m_din  = h_mem_wr ? h_wdata[15:0] : rx_word;
`ifdef MIMIC_SRAM_MACRO
    RM_IHPSG13_1P_1024x32_c2_bm_bist u_sram (
        .A_CLK(clk), .A_MEN(m_wen | m_ren), .A_WEN(m_wen), .A_REN(m_ren),
        .A_ADDR(m_addr), .A_DIN({m_din, m_din}), .A_DLY(1'b1), .A_DOUT(both), .A_BM({{16{m_bank}}, {16{~m_bank}}}),
        .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0), .A_BIST_REN(1'b0),
        .A_BIST_ADDR(10'd0), .A_BIST_DIN(32'd0), .A_BIST_BM(32'd0));
`else
    reg [15:0] mem [0:1023], upper [0:1023];
    reg [31:0] m_dout_q;  integer k;
    initial for (k = 0; k < 1024; k = k + 1) {upper[k], mem[k]} = 32'd0;
    always @(posedge clk) begin
        if (m_wen && !m_bank) mem[m_addr] <= m_din;
        if (m_wen &&  m_bank) upper[m_addr] <= m_din;
        if (m_ren && !m_wen) m_dout_q <= {upper[m_addr], mem[m_addr]};
    end
    assign both = m_dout_q;
`endif

    // ------------------------------------------------------- the next state
    // In the order of MimicStore.step, on copies; then into the flip-flops.
    integer i;
    reg [N_SM*5-1:0] n_page_pins, n_pend_page;
    reg [N_SM-1:0]   n_pend, n_hold, n_pages_en;
    reg              n_pg_busy, n_pg_have, n_pg_jump, n_picked, prefer_higher;
    reg [1:0]        n_pg_sm;
    reg [4:0]        n_pg_page, w5;
    reg [5:0]        n_pg_word;
    reg [9:0]        n_tx_addr, n_rx_addr, n_tx_end, n_rx_end, n_ptr;
    reg [1:0]        n_tx_sm, n_rx_sm;
    reg              n_tx_run, n_tx_have, n_rx_run, n_rx_have, n_refill;
    reg              n_rx_look, n_rx_bytes, n_ans_have, n_ans_odd, n_rx_poke, n_rx_wr;
    reg [15:0]       n_rx_word;
    wire [6:0] seq_rel = seq_addr - A_SM_BASE;
    always @* begin
        n_page_pins = page_pins;  n_pend_page = pend_page;  n_pend = pend;  n_hold = hold;  n_pages_en = pages_en;
        n_pg_busy = pg_busy;  n_pg_have = pg_have;  n_pg_jump = pg_jump;  n_pg_sm = pg_sm;  n_pg_page = pg_page;
        n_pg_word = pg_word;  n_tx_addr = tx_addr;  n_rx_addr = rx_addr;  n_tx_end = tx_end;  n_rx_end = rx_end;
        n_tx_sm = tx_sm;  n_rx_sm = rx_sm;  n_tx_run = tx_run;  n_tx_have = tx_have;  n_rx_run = rx_run;
        n_rx_have = rx_have;  n_rx_word = rx_word;  n_ptr = ptr;  n_refill = refill & ~f_ahead;  n_picked = 1'b0;
        n_rx_look = rx_look;  n_rx_bytes = rx_bytes;  n_ans_have = ans_have;  n_ans_odd = ans_odd;
        n_rx_poke = rx_poke;  n_rx_wr = rx_wr;
        w5 = 5'd0;

        // what the machines wrote to the page pins, then the host's request
        for (i = 0; i < N_SM; i = i + 1) begin
            if (pages_en[i] && !hold[i] && page_mask[5*i +: 5] != 5'd0) begin
                w5 = (page_pins[5*i +: 5] & ~page_mask[5*i +: 5]) | (page_val[5*i +: 5] & page_mask[5*i +: 5]);
                n_page_pins[5*i +: 5] = w5;
                n_pend[i] = 1'b1;  n_pend_page[5*i +: 5] = w5;  n_hold[i] = 1'b1;
            end
        end
        if (own && h_we && h_addr == A_PAGE_LOAD) begin
            n_pend[h_wdata[9:8]] = 1'b1;  n_pend_page[5*h_wdata[9:8] +: 5] = h_wdata[4:0];  n_hold[h_wdata[9:8]] = 1'b1;
        end
        // At retirement start after the owner, wrapping if necessary.
        prefer_higher = fair_pages && pg_busy && |(n_pend & higher);
        if (eng == E_WORD) begin n_pg_have = 1'b0;  n_pg_word = pg_word + 6'd1; end
        if (eng == E_JUMP) n_pg_jump = 1'b1;
        if (eng == E_TX)   n_tx_have = 1'b0;
        if (eng == E_LOOK) n_ans_have = 1'b0;
        if (pg_busy && pg_jump) begin                 // the forced jump runs in this clock
            n_hold[pg_sm] = n_pend[pg_sm];            // (asked for again meanwhile: it stays held)
            n_pg_busy = 1'b0;  n_pg_jump = 1'b0;
        end
        if (!n_pg_busy) begin
            for (i = 0; i < N_SM; i = i + 1) begin    // low first within the chosen set
                if (n_pend[i] && !n_picked && (!prefer_higher || higher[i])) begin
                    n_picked = 1'b1;  n_pend[i] = 1'b0;  n_hold[i] = 1'b1;
                    n_pg_busy = 1'b1;  n_pg_sm = i[1:0];  n_pg_page = n_pend_page[5*i +: 5];
                    n_pg_word = 6'd0;  n_pg_have = 1'b0;  n_pg_jump = 1'b0;
                end
            end
        end
        if (f_page) n_pg_have = 1'b1;
        if (f_tx) n_tx_have = !tx_wide || tx_high;
        if ((f_tx && !tx_high) || (eng == E_TX && tx_wide)) begin
            n_tx_addr = tx_addr + 10'd1;
            if (tx_addr + 10'd1 == tx_end) n_tx_run = 1'b0;
        end
        // A host bank change or a write to the prefetched word makes that read stale.
        if (bank_write && h_wdata[0] != bank[0]) n_refill = 1'b1;
        if (f_rx && bank[2] == bank[0] && rx_addr == ptr) n_refill = 1'b1;
        if (f_rx && rx_wr) begin                      // a write at an address: no next address, no end
            n_rx_have = 1'b0;  n_rx_wr = 1'b0;
        end else if (f_rx) begin
            n_rx_have = 1'b0;  n_rx_addr = rx_addr + 10'd1;
            if (rx_addr + 10'd1 == rx_end) n_rx_run = 1'b0;
        end
        if (f_look) begin                             // the answer is the memory's in the next clock
            n_ans_have = 1'b1;  n_ans_odd = rx_word[0];  n_rx_have = 1'b0;
        end
        if (eng == E_RX) begin
            n_rx_word = rx_top[rx_sm] ? rx_head[32*rx_sm + 16 +: 16] : rx_head[32*rx_sm +: 16];
            n_rx_have = 1'b1;
            if (rx_poke && rx_head[32*rx_sm + LOOK_WRITE_LSB]) begin
                n_rx_wr = 1'b1;  n_rx_word = rx_head[32*rx_sm +: 16];  n_rx_addr = rx_head[32*rx_sm + 16 +: 10];
            end
        end

        // EXTCTRL bit 29, on its way through the write sequencer like the rest of the register
        if (seq_setup && seq_addr >= A_SM_BASE && seq_rel[6:4] < N_SM && seq_rel[3:0] == A_SM_EXTCTRL)
            n_pages_en[seq_rel[5:4]] = seq_data[EXTCTRL_PAGES_LSB];

        // the host's writes to the store's registers
        if (own && h_addr == A_STORE_PTR && h_we) begin n_ptr = h_wdata[9:0];  n_refill = 1'b1; end
        if (own && h_addr == A_STORE_DATA)        begin n_ptr = ptr + 10'd1;   n_refill = 1'b1; end
        if (load_tx) begin
            n_tx_addr = h_wdata[9:0];  n_tx_end = h_wdata[25:16];  n_tx_sm = h_wdata[29:28];
            // In wide mode RUN with equal addresses means one full
            // traversal. A mismatched parity would split a pair.
            n_tx_run = h_wdata[31] && (h_wdata[STREAM_WIDE_LSB]
                       ? h_wdata[0] == h_wdata[16] : h_wdata[9:0] != h_wdata[25:16]);
            n_tx_have = 1'b0;
        end
        if (own && h_we && h_addr == A_STREAM_RX) begin
            n_rx_addr = h_wdata[9:0];  n_rx_end = h_wdata[25:16];  n_rx_sm = h_wdata[29:28];
            n_rx_look = h_wdata[STREAM_LOOK_LSB];  n_rx_bytes = h_wdata[STREAM_LOOK_LSB] && h_wdata[STREAM_BYTES_LSB];
            // looking up has no end: it runs until the host stops it
            n_rx_run = h_wdata[31] && (h_wdata[STREAM_LOOK_LSB] || h_wdata[9:0] != h_wdata[25:16]);
            n_rx_have = 1'b0;  n_ans_have = 1'b0;
            n_rx_poke = h_wdata[STREAM_LOOK_LSB] && h_wdata[STREAM_WRITES_LSB] && !h_wdata[STREAM_BYTES_LSB];
            n_rx_wr = 1'b0;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wait_q <= 1'b0;  ew <= 2'b00;
            ptr <= 10'd0;  refill <= 1'b0;  ahead_q <= 16'd0;  pg_data_q <= 16'd0;  tx_word_q <= 16'd0;
            rx_word <= 16'd0;  last_rd <= F_NONE;  page_pins <= {N_SM*5{1'b0}};  pend_page <= {N_SM*5{1'b0}};
            pend <= {N_SM{1'b0}};  hold <= {N_SM{1'b0}};  pages_en <= {N_SM{1'b0}};
            pg_busy <= 1'b0;  pg_have <= 1'b0;  pg_jump <= 1'b0;  pg_sm <= 2'd0;  pg_page <= 5'd0;  pg_word <= 6'd0;
            tx_addr <= 10'd0;  tx_end <= 10'd0;  rx_addr <= 10'd0;  rx_end <= 10'd0;  tx_sm <= 2'd0;  rx_sm <= 2'd0;
            tx_run <= 1'b0;  tx_have <= 1'b0;  rx_run <= 1'b0;  rx_have <= 1'b0;
            tx_wide <= 1'b0;  tx_low <= 16'd0;
            ans_q <= 16'd0;  rx_look <= 1'b0;  rx_bytes <= 1'b0;  ans_have <= 1'b0;  ans_odd <= 1'b0;
            rx_poke <= 1'b0;  rx_wr <= 1'b0;
            bank <= 4'd0;
        end else begin
            wait_q <= (h_we && !own && seq_target && |ew) || (waiting && !seq_idle);
            ew     <= {ew[0], eng == E_WORD};
            // A busy engine cannot switch halfway through a transfer.
            // A new page request on this edge starts in the selected bank.
            if (bank_write) begin
                bank[0] <= h_wdata[0];
                if (!tx_run && !tx_have) bank[1] <= h_wdata[1];
                if (!rx_run) bank[2] <= h_wdata[2];
                if (hold == 0) bank[3] <= h_wdata[3];
            end
            ptr <= n_ptr;  refill <= n_refill;
            ahead_q <= ahead;  pg_data_q <= pg_data;  tx_word_q <= tx_word;  rx_word <= n_rx_word;
            if (load_tx) tx_wide <= h_wdata[STREAM_WIDE_LSB];
            // While asking for the high half, save the low half from
            // the memory output or, after an interruption, tx_word_q.
            if (f_tx && tx_high) tx_low <= tx_word;
            ans_q <= ans;
            last_rd <= f_ahead ? F_AHEAD : f_page ? F_PAGE : f_tx ? F_TX : f_look ? F_LOOK : F_NONE;
            rx_look <= n_rx_look;  rx_bytes <= n_rx_bytes;  ans_have <= n_ans_have;  ans_odd <= n_ans_odd;
            rx_poke <= n_rx_poke;  rx_wr <= n_rx_wr;
            page_pins <= n_page_pins;  pend_page <= n_pend_page;  pend <= n_pend;  hold <= n_hold;
            pages_en <= n_pages_en;
            pg_busy <= n_pg_busy;  pg_have <= n_pg_have;  pg_jump <= n_pg_jump;  pg_sm <= n_pg_sm;
            pg_page <= n_pg_page;  pg_word <= n_pg_word;
            tx_addr <= n_tx_addr;  tx_end <= n_tx_end;  rx_addr <= n_rx_addr;  rx_end <= n_rx_end;
            tx_sm <= n_tx_sm;  rx_sm <= n_rx_sm;
            tx_run <= n_tx_run;  tx_have <= n_tx_have;  rx_run <= n_rx_run;  rx_have <= n_rx_have;
        end
    end

    // Only a host strobe can change policy. The old setting applies
    // to a simultaneous grant, and the current service always finishes.
    always @(posedge clk or negedge rst_n)
        if (!rst_n) fair_pages <= 1'b0;
        else if (h_we && h_addr == A_PAGE_ORDER) fair_pages <= h_wdata[0];
    // -------------------------------------------------------- bank selection
    // Each client sees 1,024 words in the low or high half of one row.
    // The four clients still take turns on one memory port.
    assign bank_addr = h_addr == A_STORE_BANK;
    assign bank_write = h_we && bank_addr && h_wdata[31:4] == 28'd0;
    assign m_bank = (h_mem_wr || f_ahead) ? bank[0] : f_page ? bank[3] :
                    (f_rx || f_look) ? bank[2] : bank[1];
    // Remember the selector used by this read. A host bank change can
    // coincide with the last read of the old bank.
    reg         read_bank;
    always @(posedge clk) read_bank <= m_bank;
    assign m_dout = read_bank ? both[31:16] : both[15:0];

    wire _unused = &{sm_enable, seq_rel[6], 1'b0};

`ifdef FORMAL
    // Proven by induction (verif/formal/store.sby), whatever the host, the
    // machines and the rest of the core do.
    reg f_past = 1'b0;
    initial assume (!rst_n);
    wire [N_SM-1:0] f_serving = pg_busy ? ({{(N_SM-1){1'b0}}, 1'b1} << pg_sm) : {N_SM{1'b0}};
    always @(posedge clk) begin
        f_past <= 1'b1;
        if (f_past) assume (rst_n);
        // (what the sequencer does, proven for it in seq.sby: it is busy for
        // the two clocks after it has taken a word, here a page word)
        if (|ew) assume (!seq_idle);
        if (f_past && rst_n) begin
            // 1. A machine is held exactly while a swap of it is asked for or under way.
            assert (hold == (pend | f_serving));
            // 2. So the engine writes a program word, and the jump that ends
            //    a swap, only to a machine that is held, ...
            if (eng == E_WORD || eng == E_JUMP) assert (hold[pg_sm]);
            // ... the word goes to that machine's memory alone, at an address inside it, ...
            if (eng == E_WORD) assert (eng_mask == f_serving && pg_word < 6'd32);
            // ... and a swap writes its 32 words before it jumps.
            if (eng == E_JUMP) assert (pg_word == 6'd32 && !pg_have);
            assert (pg_word <= 6'd32);
            assert (!pg_have || pg_word < 6'd32);
            assert (!pg_jump || (pg_busy && pg_word == 6'd32 && !pg_have));
            // 3. The host goes first: with an access of the host to the core,
            //    the core sees that access and nothing else.
            if (h_bus) assert (c_addr == h_addr && c_we == (h_we | again) && c_re == h_re && c_wdata == h_wdata && !eng_imem);
            // 3a. A write of the host's that the sequencer refuses waits, and
            //     is made again in the first clock the sequencer is free. While
            //     it waits the engine has no access, so nothing but the
            //     sequencer's own two clocks can keep it waiting.
            if ($past(rst_n) && $past(h_we && !own && seq_target && |ew)) assert (wait_q);
            if (wait_q && !(h_we | h_re)) assert (eng == E_NONE && !c_re && c_addr == h_addr && c_wdata == h_wdata
                                                  && c_we == seq_idle);
            if (wait_q) assert ($past(!seq_idle));                    // it waits only for a busy sequencer
            if ($past(rst_n) && $past(wait_q && !(h_we | h_re) && seq_idle)) assert (!wait_q);
            // 4. The engine never writes a full queue and never reads an empty one.
            if (eng == E_TX) assert (!tx_full[tx_sm]);
            if (eng == E_RX) assert (!rx_empty[rx_sm]);
            if (eng == E_LOOK) assert (!tx_full[rx_sm] && c_we && !c_re && c_addr[3:0] == A_SM_TXF &&
                                       c_addr[6:4] == 3'd2 + {1'b0, rx_sm});     // the asking machine's TX queue
            // 5. The memory does one thing a clock.
            assert (!(m_wen && m_ren));
            assert ({1'b0, h_mem_wr} + f_ahead + f_page + f_rx + f_tx + f_look <= 3'd1);
            // 6. A stream runs only while it has something left to move, and one
            //    into the store writes at its own address, inside what it was given.
            assert (!tx_run || tx_wide || tx_addr != tx_end);
            if (f_tx) assert (m_ren && m_addr == tx_addr && tx_run && !tx_have);
            if (tx_wide && tx_have) assert (tx_run && tx_high);
            if (eng == E_TX) assert (c_we && c_addr == a_tx_txf && c_wdata[31:16] == tx_word
                                     && c_wdata[15:0] == (tx_wide ? tx_low : tx_word));
            if ($past(rst_n && tx_wide && !load_tx)) begin
                if ($past(f_tx && !tx_high))
                    assert (tx_high && tx_run && !tx_have && tx_addr == $past(tx_addr) + 10'd1);
                if ($past(f_tx && tx_high))
                    assert (tx_have && $stable(tx_addr) && tx_low == $past(tx_word));
                if ($past(tx_have && eng != E_TX))
                    assert (tx_have && $stable(tx_addr) && $stable(tx_low) && $stable(tx_word));
                if ($past(eng == E_TX))
                    assert (!tx_have && tx_addr == $past(tx_addr) + 10'd1 && tx_run == (tx_addr != tx_end));
            end
            assert (!rx_run || rx_look || rx_addr != rx_end);
            assert (!rx_have || rx_run);
            if (f_rx) assert (m_addr == rx_addr && rx_run && (rx_wr || rx_addr != rx_end));
            assert (!rx_wr || (rx_have && rx_poke));
            assert (!rx_poke || (rx_look && !rx_bytes));
            // 6a. A look-up reads the memory and never writes it; its one answer
            //     is under way only while it is switched on; and the answer goes
            //     out before the next question is looked up.
            if (rx_look && !rx_poke) assert (!f_rx && !(m_wen && !h_mem_wr));
            if (rx_look && f_rx) assert (rx_wr);
            if (f_look) assert (m_ren && !m_wen && m_addr == look_addr && rx_run);
            assert (!ans_have || (rx_run && rx_look));
            assert (!rx_bytes || rx_look);
            assert (!(f_look && ans_have));
            // 7. An access to the store's own registers never reaches the core.
            if (own) assert (!(c_we && c_addr == h_addr && eng == E_NONE) && !(c_re && eng == E_NONE));
            // 8. The host is shown a register of the store whenever it names one.
            if (mine && h_addr == A_STORE_PTR) assert (h_rdata == {22'd0, ptr});
            if (!mine) assert (h_rdata == c_rdata);
        end
        // Reachable: a swap from start to end, and host and engine wanting the bus in one clock.
        cover (f_past && rst_n && pg_busy && pg_jump);
        cover (f_past && rst_n && h_bus && pg_busy && pg_have && seq_idle);
        cover (f_past && rst_n && again && pg_busy);                  // a waiting write made again in the middle of a swap
        cover (f_past && rst_n && eng == E_RX && f_rx);
        cover (f_past && rst_n && eng == E_LOOK && rx_bytes && ans_odd);
        cover (f_past && rst_n && f_rx && rx_wr);                      // a write at an address reaches the memory
        cover (f_past && rst_n && rx_wr && h_mem_wr);                  // ... and waits a clock for the host's
        cover (f_past && rst_n && tx_wide && f_tx && tx_addr == tx_end);
        cover (f_past && rst_n && tx_wide && eng == E_TX && tx_addr == 0 && tx_end == 1);
        cover (f_past && rst_n && tx_wide && tx_have && tx_full[tx_sm]);
    end
`endif
endmodule

`default_nettype wire
