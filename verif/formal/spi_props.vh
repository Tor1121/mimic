// SPDX-License-Identifier: Apache-2.0
//
// Formal properties of mimic_spi; included in the module when FORMAL is
// defined (verif/formal/spi.sby), not part of the chip.
//
// What is proven, for all time, by induction: the block does what a second
// description of the protocol says, one written from the pins' side.
//
// THE MASTER is any SPI master that keeps the rules in docs/registers.md:
// mode 0, SCK low while chip select moves, and at least F_MIN_HALF clocks
// between any two changes of SCK or chip select. The documented limit is 4
// (SCK no faster than clk/8); the proof is run at 3. MOSI changes only while
// SCK is low. Everything else is free: how long each phase of SCK lasts, when
// chip select rises (also in the middle of a byte or a word), the bytes sent,
// the register contents returned, the FIFO word widths. Contents may change in
// any clock: a queue does, when a machine pushes a word or a link takes one.
// (Until December 27 the proof assumed that nothing but the host changes a
// register. That hid two faults: a word could be removed unseen.)
//
// A SECOND, FASTER MASTER (F_WRITES_ONLY, task `fastwrite` with F_MIN_HALF 2):
// one that only writes. For it the theorems about write strobes are proven
// with two clocks between changes. The theorem about MISO is left out
// there: the block moves MISO three clocks after SCK falls, which is too
// late for such a master, and it has no need of MISO. With the filter off
// (task `fastwrite_off`) the same is proven with ONE clock between changes.
// The rules for a real master are one clock more than the proofs need,
// because a real edge does not arrive on the chip's clock edge: three
// clocks to a level with the filter (clk/6), two without (clk/4).
//
// SPIKES. With the filter on (every task but the three `_off` ones) the
// wires between the master and the block may show the wrong level for one
// sample: SCK, chip select, MOSI and the three other data lines, each on its
// own. The rules: never in two samples running on one wire; on SCK and chip
// select, not in the sample of a real change of that wire, the one before
// or the one after; on the data lines, not in the sample after SCK is first
// seen high (that is when the block reads them). With F_FILTER_OFF there
// are no spikes and the block is asked to be the block without a filter.
// These rules are those under which a spike changes NOTHING, the clock of a
// strobe included. They are narrower than what the filter survives (a spike
// next to a wire's own change only moves the moment the change is seen) and
// say nothing of what it does not survive (a level three samples long with
// its middle sample wrong is lost): test/filter_frames.py and
// sw/tests/test_spike_filter_rule.py have both.
//
// FOUR DATA LINES (SYSCFG.HOSTNIB_W, HOSTNIB_R; `hostnib` here). The master
// may set either bit at any time. The data of a FIFO register's
// transaction then travels four bits to an SCK cycle: written on
// {dq_in, mosi}, read from {miso, dq_out}. The shadow knows the rule from the
// pins' side, and the theorems are the same ones: a write strobe for every
// complete word, the right half byte on the four outputs at every rising
// edge of a read. One more: dq_out_en, which hands three output pins to the
// port, is high only inside the data of such a read.
//
// THE SHADOW follows the raw pins, not the block's synchronised copies, and
// says what a transaction means: command byte, address, words of one, two or
// four bytes, least significant byte first.
//
// THE THEOREMS (section 3):
//   - a write strobe comes once for every complete word, within three clocks
//     of the SCK edge that completes it (four with the filter on), with that
//     word's address and data (a narrow word repeated to fill 32 bits), and
//     never otherwise;
//   - a read strobe comes once for every word read, within three clocks of
//     the SCK edge that takes the word's first bit (four with the filter
//     on), and never otherwise;
//   - at every rising SCK edge MISO carries the right bit: the status byte
//     during the command, the register's content during a read (as it was in
//     the one clock in which it was copied; narrow FIFO words from the low
//     or the top end), zero during a write;
//   - from that clock until the read strobe, or until chip select rises,
//     rd_hold is up, and at no other time; with the strobe of an RX FIFO's
//     read, rd_got says whether the FIFO held a word when it was copied.
//
// THE GLUE (section 4) relates the block's registers to the shadow two clocks
// earlier (three with the filter on). These are assertions too: they are proven, not assumed, and exist
// to make the theorems inductive.

`ifndef F_MIN_HALF
`define F_MIN_HALF 3
`endif
// The block follows the master F_LAG clocks behind: two through the
// synchronisers, and one more through the spike filter when it is on.
`ifdef F_FILTER_OFF
`define F_LAG 2
`else
`define F_LAG 3
`endif

    // ------------------------------------------------------------------
    // 1. The master
    // ------------------------------------------------------------------
    reg        f_past = 1'b0;
    reg [2:0]  f_t = 3'd0;                          // clocks since reset, saturating
    // The spikes are free (with the filter off there are none); what the
    // master sends is the pin without them.
    wire       f_spk_sck = $anyseq, f_spk_csn = $anyseq, f_spk_mosi = $anyseq;
    wire [2:0] f_spk_dq = $anyseq;
    wire       f_sck  = sck  ^ f_spk_sck;
    wire       f_csn  = csn  ^ f_spk_csn;
    wire       f_mosi = mosi ^ f_spk_mosi;
    wire [2:0] f_dq   = dq_in ^ f_spk_dq;
    reg [3:0]  f_sck_h = 4'b0000;                   // the master's SCK as it was 1 to 4 clocks ago
    reg [3:0]  f_csn_h = 4'b1111;
    reg [1:0]  f_mosi_h = 2'b00;
    reg [5:0]  f_dq_h = 6'd0;                       // its three data lines, 1 and 2 clocks ago
    reg [2:0]  f_xsck_h = 3'b000, f_xcsn_h = 3'b000;     // the spikes, 1 to 3 clocks ago
    reg [1:0]  f_xmosi_h = 2'b00;
    reg [5:0]  f_xdq_h = 6'd0;
    reg [1:0]  f_nib_p;
    reg [2:0]  f_since_sck = 3'd7, f_since_csn = 3'd7;   // clocks since the last change
    reg [3*N_SM-1:0] f_hostw_p;
    reg [7:0]  f_wr_ext = 8'd0, f_wr_sys = 8'd0;         // a write to that kind of register, 1 to 8 clocks ago

    wire f_sck_changed = f_sck != f_sck_h[0];
    wire f_csn_changed = f_csn != f_csn_h[0];

    initial assume (!rst_n);
    always @(posedge clk) begin
        f_past <= 1'b1;
        if (f_t != 3'd7) f_t <= f_t + 3'd1;
        f_sck_h  <= {f_sck_h[2:0], f_sck};
        f_csn_h  <= {f_csn_h[2:0], f_csn};
        f_mosi_h <= {f_mosi_h[0], f_mosi};
        f_dq_h   <= {f_dq_h[2:0], f_dq};
        f_xsck_h  <= {f_xsck_h[1:0], f_spk_sck};
        f_xcsn_h  <= {f_xcsn_h[1:0], f_spk_csn};
        f_xmosi_h <= {f_xmosi_h[0], f_spk_mosi};
        f_xdq_h   <= {f_xdq_h[2:0], f_spk_dq};
        f_nib_p  <= hostnib;
        f_since_sck <= f_sck_changed ? 3'd1 : (f_since_sck == 3'd7 ? 3'd7 : f_since_sck + 3'd1);
        f_since_csn <= f_csn_changed ? 3'd1 : (f_since_csn == 3'd7 ? 3'd7 : f_since_csn + 3'd1);
        f_hostw_p <= hostw;
        f_wr_ext <= {f_wr_ext[6:0], bus_we && addr >= A_SM_BASE && addr[3:0] == A_SM_EXTCTRL};
        f_wr_sys <= {f_wr_sys[6:0], bus_we && addr == A_SYSCFG};
    end

    always @(*) begin
        if (f_past) assume (rst_n);
        if (f_t < 3'd4) assume (f_csn && !f_sck && !f_mosi);     // idle through and just after reset
        if (f_t < 3'd4) assume (!f_spk_sck && !f_spk_csn && !f_spk_mosi && f_spk_dq == 3'd0);
        if (f_csn && f_csn_h[0]) assume (!f_sck);               // SCK rests low
        if (f_sck_changed)
            assume (f_since_sck >= `F_MIN_HALF && f_since_csn >= `F_MIN_HALF && !f_csn && !f_csn_h[0]);
        if (f_csn_changed)
            assume (f_since_sck >= `F_MIN_HALF && f_since_csn >= `F_MIN_HALF && !f_sck && !f_sck_h[0]);
        if (f_mosi != f_mosi_h[0]) assume (!f_sck && !f_sck_h[0]);
        if (f_dq != f_dq_h[2:0]) assume (!f_sck && !f_sck_h[0]);
        if (f_t < 3'd4) assume (f_dq == 3'd0);
`ifdef F_FILTER_OFF
        assume (!filter);                                       // the port as it was: every sample counts,
        assume (!f_spk_sck && !f_spk_csn && !f_spk_mosi && f_spk_dq == 3'd0);       // so there must be no spike
`else
        assume (filter);
        // the spikes
        assume (!(f_spk_sck && f_xsck_h[0]));                   // never two samples in a row
        assume (!(f_spk_csn && f_xcsn_h[0]));
        if (f_sck_changed) assume (!f_spk_sck && !f_xsck_h[0]); // not at a real change, nor just before
        if (f_csn_changed) assume (!f_spk_csn && !f_xcsn_h[0]);
        if (f_since_sck == 3'd1) assume (!f_spk_sck);           // nor just after
        if (f_since_csn == 3'd1) assume (!f_spk_csn);
        // the data lines: not in the sample the block reads, the one after
        // the sample in which SCK is first high
        if (f_sck_h[0] && !f_sck_h[1]) assume (!f_spk_mosi && f_spk_dq == 3'd0);
`endif
        // Both settings are registers of the host's own. They change some
        // clocks after its write to SYSCFG or EXTCTRL, also with chip select
        // still low, and at no other time. (The sequencer needs two clocks,
        // and a write that has to wait for it two more; eight are allowed.)
        if (f_past && !(|f_wr_sys)) assume (hostnib == f_nib_p);
`ifdef F_WRITES_ONLY
        // the fast master only writes: every command byte has its top bit set
        if (fs_byte_end && fs_cmd) assume (fs_rx[7]);
`endif
        if (f_past && !(|f_wr_ext)) assume (hostw == f_hostw_p);
    end

    // ------------------------------------------------------------------
    // 2. The shadow
    // ------------------------------------------------------------------
    function [1:0] f_last_byte(input [6:0] a, input [3*N_SM-1:0] hw);
        reg [6:0] rel;
        reg [1:0] code;
        begin
            rel  = a - A_SM_BASE;
            code = hw[3*rel[5:4] +: 2];
            if (a == A_IMEM_DATA)
                f_last_byte = 2'd1;
            else if (a >= A_SM_BASE && rel[6:4] < N_SM && (rel[3:0] == A_SM_TXF || rel[3:0] == A_SM_RXF))
                f_last_byte = (code == 2'd1) ? 2'd0 : (code == 2'd2) ? 2'd1 : 2'd3;
            else
                f_last_byte = 2'd3;
        end
    endfunction

    function f_fifo(input [6:0] a);
        reg [6:0] rel;
        begin
            rel = a - A_SM_BASE;
            f_fifo = a >= A_SM_BASE && rel[6:4] < N_SM && (rel[3:0] == A_SM_TXF || rel[3:0] == A_SM_RXF);
        end
    endfunction

    function f_top_end(input [6:0] a, input [3*N_SM-1:0] hw);
        reg [6:0] rel;
        begin
            rel = a - A_SM_BASE;
            f_top_end = a >= A_SM_BASE && rel[6:4] < N_SM
                        && (rel[3:0] == A_SM_TXF || rel[3:0] == A_SM_RXF) && hw[3*rel[5:4] + 2];
        end
    endfunction

    wire f_rise = f_sck && !f_sck_h[0] && !f_csn;

    // shadow state: {bit, command, write, address, byte, shifted bits}
    reg [2:0]  fs_bit = 3'd0;
    reg        fs_cmd = 1'b1;
    reg        fs_rw = 1'b0;
    reg [6:0]  fs_addr = 7'd0;
    reg [1:0]  fs_byte = 2'd0;
    reg [6:0]  fs_shift = 7'd0;
    reg [23:0] fs_low = 24'd0;                    // earlier bytes of the word being written
    reg [31:0] fs_rword = 32'd0;                  // the word being read
    reg [31:0] fs_copy = 32'd0;                   // the word copied for the next read ...
    reg        fs_got = 1'b0;                     // ... and whether there was one
    reg        fs_open = 1'b0;                    // copied, not removed yet
    reg [7:0]  fs_status = 8'd0;

    // four lines: in the data of a FIFO register's transaction, if the mode says so
    wire       fs_nib  = !fs_cmd && f_fifo(fs_addr) && (fs_rw ? hostnib[0] : hostnib[1]);
    wire [7:0] fs_rx   = fs_nib ? {fs_shift[3:0], f_dq, f_mosi} : {fs_shift, f_mosi};
    wire [1:0] fs_last = f_last_byte(fs_addr, hostw);
    wire       fs_byte_end = f_rise && (fs_nib ? fs_bit[2] : fs_bit == 3'd7);
    wire       fs_word_end = fs_byte_end && !fs_cmd && fs_byte == fs_last;
    wire [31:0] fs_word = (fs_last == 2'd0) ? {4{fs_rx}}
                        : (fs_last == 2'd1) ? {2{fs_rx, fs_low[7:0]}}
                        :                     {fs_rx, fs_low};
    wire       fs_first_read_bit = f_rise && !fs_cmd && !fs_rw && fs_bit == 3'd0 && fs_byte == 2'd0;
    wire [31:0] fs_rnow  = fs_first_read_bit ? fs_copy : fs_rword;
    wire [1:0] fs_rbyte = (f_top_end(fs_addr, hostw) ? ~fs_last : 2'd0) + fs_byte;
    wire [7:0] fs_out   = fs_cmd ? fs_status : fs_rw ? 8'd0 : fs_rnow[8*fs_rbyte +: 8];

    wire f_write_event = fs_word_end && fs_rw;
    wire f_read_event  = fs_first_read_bit;

    // what the block still owes
    reg        f_w_due = 1'b0, f_r_due = 1'b0;
    reg [1:0]  f_w_age = 2'd0, f_r_age = 2'd0;
    reg [6:0]  f_w_addr = 7'd0, f_r_addr = 7'd0;
    reg [31:0] f_w_data = 32'd0;

    always @(posedge clk) begin
        if (f_csn_h[`F_LAG-1]) fs_status <= fifo_status;    // taken F_LAG clocks after chip select falls

        if (f_csn) begin
            fs_bit <= 3'd0;  fs_cmd <= 1'b1;  fs_byte <= 2'd0;  fs_rw <= 1'b0;
        end else if (f_rise) begin
            fs_shift <= fs_rx[6:0];
            fs_bit <= fs_nib ? {~fs_bit[2], 2'b00} : fs_bit + 3'd1;
            if (fs_first_read_bit) fs_rword <= fs_copy;
            if (fs_byte_end) begin
                if (fs_cmd) begin
                    fs_cmd <= 1'b0;  fs_rw <= fs_rx[7];  fs_addr <= fs_rx[6:0];  fs_byte <= 2'd0;
                end else begin
                    fs_byte <= fs_word_end ? 2'd0 : fs_byte + 2'd1;
                    case (fs_byte)
                        2'd0: fs_low[7:0]   <= fs_rx;
                        2'd1: fs_low[15:8]  <= fs_rx;
                        2'd2: fs_low[23:16] <= fs_rx;
                        default: ;
                    endcase
                end
            end
        end

        if (f_w_due) f_w_age <= f_w_age + 2'd1;
        if (f_r_due) f_r_age <= f_r_age + 2'd1;
        if (bus_we) f_w_due <= 1'b0;
        if (bus_re) f_r_due <= 1'b0;
        if (f_write_event) begin
            f_w_due <= 1'b1;  f_w_age <= 2'd0;  f_w_addr <= fs_addr;  f_w_data <= fs_word;
        end
        if (f_read_event) begin
            f_r_due <= 1'b1;  f_r_age <= 2'd0;  f_r_addr <= fs_addr;
        end
    end

    // ------------------------------------------------------------------
    // 3. The theorems
    // ------------------------------------------------------------------
    wire f_live = f_t >= 3'd4;

    always @(*) begin
        if (f_live) begin
            // a write strobe: only for a complete word, and that word
            if (bus_we) assert (f_w_due && bus_addr == f_w_addr && bus_wdata == f_w_data);
            if (f_w_due) assert (f_w_age <= `F_LAG);                // and within F_LAG + 1 clocks
            if (f_write_event) assert (!f_w_due || bus_we);         // never two outstanding

            // a read strobe: only for a word whose first bit has been taken
            if (bus_re) assert (f_r_due && bus_addr == f_r_addr);
            if (f_r_due) assert (f_r_age <= `F_LAG);
            if (f_read_event) assert (!f_r_due || bus_re);

            assert (!(bus_we && bus_re));

`ifdef F_WRITES_ONLY
            assert (!bus_re);                                       // a write never reads
            if (!fs_cmd) assert (fs_rw);                            // (what makes that inductive)
            assert (!f_r_due && f_rev == 4'b0000);
            assert (!dq_out_en);                                    // and never takes the three pins
`else
            // what the master samples: a bit on MISO, or half a byte on four pins
            // (during a write on four lines MISO is zero, as during any write)
            if (f_rise && !(fs_nib && !fs_rw)) assert (miso == fs_out[3'd7 - fs_bit]);
            if (f_rise && fs_nib && !fs_rw)
                assert (dq_out_en && {miso, dq_out} == (fs_bit[2] ? fs_out[3:0] : fs_out[7:4]));
`endif
            // the three pins are the port's only inside the data of a read
            // on four lines (as the block sees the pins, F_LAG clocks on)
            if (dq_out_en) assert (!f_csn_h[`F_LAG-1] && !fd_cmd && !fd_rw && f_fifo(fd_addr) && hostnib[1]);
            if (f_csn_h[`F_LAG-1] && f_csn_h[`F_LAG]) assert (!dq_out_en);
        end
    end

    // A written word stays where it is. The store may put a write that the
    // write sequencer refused on the bus again, up to two clocks after the
    // strobe, taking the address and the data from this block's outputs
    // (src/mimic_store.v, `wait_q`). So for three clocks after a write
    // strobe neither changes and no other strobe comes.
    reg [1:0]  f_we_age = 2'd3;             // clocks since the last write strobe, up to 3
    reg [6:0]  f_we_addr;
    reg [31:0] f_we_data;
    always @(posedge clk) begin
        if (bus_we) begin
            f_we_age <= 2'd0;  f_we_addr <= bus_addr;  f_we_data <= bus_wdata;
        end else if (f_we_age != 2'd3)
            f_we_age <= f_we_age + 2'd1;
    end
    always @(*) begin
        if (f_live && f_we_age != 2'd3)
            assert (!bus_we && !bus_re && bus_addr == f_we_addr && bus_wdata == f_we_data);
    end

    // ------------------------------------------------------------------
    // 4. The glue: the block is the shadow, F_LAG clocks later
    // ------------------------------------------------------------------
    localparam FW = 3 + 1 + 1 + 7 + 2 + 7 + 24;
    wire [FW-1:0] fs_state = {fs_bit, fs_cmd, fs_rw, fs_addr, fs_byte, fs_shift, fs_low};
    reg  [FW-1:0] fs_d1 = {3'd0, 1'b1, 1'b0, 7'd0, 2'd0, 7'd0, 24'd0};
    reg  [FW-1:0] fs_d2 = {3'd0, 1'b1, 1'b0, 7'd0, 2'd0, 7'd0, 24'd0};
    reg  [FW-1:0] fs_d3 = {3'd0, 1'b1, 1'b0, 7'd0, 2'd0, 7'd0, 24'd0};
    reg  [3:0]    f_wev = 4'b0000, f_rev = 4'b0000, f_lev = 4'b0000;   // events, 1 to 4 clocks old
    reg  [6:0]    f_rise_h = 7'd0;                                  // rising edges, 1 to 7 clocks old

    wire f_load_event = (fs_byte_end && fs_cmd && !fs_rx[7])
                        || (fs_word_end && !fs_rw);

    always @(posedge clk) begin
        fs_d1 <= fs_state;  fs_d2 <= fs_d1;  fs_d3 <= fs_d2;
        f_wev <= {f_wev[2:0], f_write_event};
        f_rev <= {f_rev[2:0], f_read_event};
        f_lev <= {f_lev[2:0], f_load_event};
        f_rise_h <= {f_rise_h[5:0], f_rise};
    end

    // F_LAG + 1 clocks after the SCK edge that asks for a word it is copied
    wire       f_copy = f_lev[`F_LAG];
    wire [6:0] f_copy_rel = fd_addr - A_SM_BASE;
    always @(posedge clk) begin
        if (f_copy) begin
            fs_copy <= bus_rdata;
            fs_got <= fifo_status[{1'b0, f_copy_rel[5:4]}];
        end
        if (f_csn_h[`F_LAG-1] || bus_re) fs_open <= 1'b0;
        else if (f_copy) fs_open <= 1'b1;
    end
    always @(*) if (f_live) begin
        assert (rword == fs_copy && rd_got == fs_got);
        // held from the copy to the strobe, or to the end of the transaction
        if (f_copy || fs_open) assert (rd_hold || bus_re);
        if (rd_hold) assert ((f_copy || fs_open) && !bus_re && !fd_rw);
        if (f_csn_h[`F_LAG-1] && f_csn_h[`F_LAG]) assert (!rd_hold);
        if (bus_re) assert (fs_open);
        // (what makes that inductive: a copy is out exactly while the host
        // could clock the first bit of a word it reads)
        assert (rd_hold == (!fd_cmd && !fd_rw && fd_bit == 3'd0 && fd_byte == 2'd0));
        assert (fs_open == ((rd_hold && !f_copy) || bus_re));
    end

    wire [2:0]  fd_bit;
    wire        fd_cmd, fd_rw;
    wire [6:0]  fd_addr, fd_shift;
    wire [1:0]  fd_byte;
    wire [23:0] fd_low;
    assign {fd_bit, fd_cmd, fd_rw, fd_addr, fd_byte, fd_shift, fd_low} = (`F_LAG == 3) ? fs_d3 : fs_d2;

    // the byte the block is sending now, by its own registers
    wire [7:0] f_cur = is_cmd ? fs_status : rw ? 8'd0 : rword[8*rd_byte +: 8];
    wire       fd_nib = !fd_cmd && f_fifo(fd_addr) && (fd_rw ? hostnib[0] : hostnib[1]);

    always @(*) begin
        if (f_live) begin
            // the synchronisers hold the harness's samples, spikes and all;
            // the levels the block goes by are what the master sent, without them
            assert (sck_s == (f_sck_h[2:0] ^ f_xsck_h));
            assert (csn_s == (f_csn_h[2:0] ^ f_xcsn_h));
            assert (mosi_s == (f_mosi_h ^ f_xmosi_h));
            assert (dq_s == (f_dq_h ^ f_xdq_h));
            assert (sck_now == f_sck_h[`F_LAG-1]);
            assert (csn_now == f_csn_h[`F_LAG-1]);
            assert (sck_f == f_sck_h[`F_LAG]);
            assert (csn_f == f_csn_h[`F_LAG]);
            assert (dq_out_en == (!csn_now && !fd_cmd && !fd_rw && f_fifo(fd_addr) && hostnib[1]));
            // the timers agree with the history
            assert ((f_since_sck == 3'd1) == (f_sck_h[0] != f_sck_h[1]));
            assert ((f_since_sck == 3'd2) == (f_sck_h[0] == f_sck_h[1] && f_sck_h[1] != f_sck_h[2]));
            assert ((f_since_csn == 3'd1) == (f_csn_h[0] != f_csn_h[1]));
            assert ((f_since_csn == 3'd2) == (f_csn_h[0] == f_csn_h[1] && f_csn_h[1] != f_csn_h[2]));
            assert (f_since_sck != 3'd0 && f_since_csn != 3'd0);
            if (f_csn_h[0] && f_csn_h[1]) assert (!f_sck_h[0]);

            // the shadow's own state is one a transaction can be in
            if (fs_cmd) assert (!fs_rw && fs_byte == 2'd0);
            if (fs_nib) assert (fs_bit[1:0] == 2'd0);
            if (!fs_cmd) assert (fs_byte <= fs_last);

            // control state
            assert (bitcnt == fd_bit);
            assert (is_cmd == fd_cmd);
            assert (rw == fd_rw);
            assert (addr == fd_addr);
            assert (bytecnt == fd_byte);
            assert (shift_in == fd_shift);

            // strobes are the shadow's events, F_LAG + 1 clocks on
            assert (bus_we == f_wev[`F_LAG]);
            assert (bus_re == f_rev[`F_LAG]);
            assert (load_read == f_lev[`F_LAG]);
            assert (f_w_due == (|f_wev[`F_LAG:0]));
            assert (f_r_due == (|f_rev[`F_LAG:0]));

            // a word being written, as far as it has come
            if (!fd_cmd && fd_rw) begin
                if (fd_byte == 2'd1) assert (bus_wdata == {4{fd_low[7:0]}});
                if (fd_byte == 2'd2) assert (bus_wdata == {2{fd_low[15:0]}});
                if (fd_byte == 2'd3) assert (bus_wdata == {fd_low[15:8], fd_low[23:0]});
            end

            // a word being read: captured in time, and the one the shadow means
            if (!fs_cmd && !fs_rw && fs_bit == 3'd0 && fs_byte == 2'd0 && f_rise_h[`F_LAG+1:0] == 0)
                assert (!load_read && f_lev[`F_LAG-1:0] == 0);
            if (!fs_cmd && !fs_rw && !(fs_bit == 3'd0 && fs_byte == 2'd0))
                assert (rword == fs_rword);

`ifndef F_WRITES_ONLY
            // the output shift register
            if (csn_now) begin
                if (f_csn_h[`F_LAG]) assert (tx_shift == fs_status);    // from the second idle clock on
            end else if (!sck_f)
                assert (tx_shift == (f_cur << bitcnt));
            else if (bitcnt != 3'd0)
                assert (tx_shift == (f_cur << (bitcnt - (fd_nib ? 3'd4 : 3'd1))));
            else
                assert (!is_cmd);                   // SCK high after a whole byte: not the command's start
`endif
        end
    end

    // ------------------------------------------------------------------
    // 5. The rules allow real traffic
    // ------------------------------------------------------------------
    reg [1:0] f_n_sck = 2'd0, f_n_csn = 2'd0, f_n_mosi = 2'd0, f_n_dq = 2'd0;   // spikes since chip select fell, up to 3
    always @(posedge clk) begin
        if (f_csn) begin
            f_n_sck <= 2'd0;  f_n_csn <= 2'd0;  f_n_mosi <= 2'd0;  f_n_dq <= 2'd0;
        end else begin
            if (f_spk_sck  && f_n_sck  != 2'd3) f_n_sck  <= f_n_sck  + 2'd1;
            if (f_spk_csn  && f_n_csn  != 2'd3) f_n_csn  <= f_n_csn  + 2'd1;
            if (f_spk_mosi && f_n_mosi != 2'd3) f_n_mosi <= f_n_mosi + 2'd1;
            if (f_spk_dq != 3'd0 && f_n_dq != 2'd3) f_n_dq <= f_n_dq + 2'd1;
        end
    end
    always @(posedge clk) begin
`ifdef F_DEEP_COVER
        // whole 32-bit words: some 250 clocks deep, run by hand (task "deep")
        cover (f_live && bus_we && !fs_nib && fs_last == 2'd3 && bus_wdata == 32'h12345678);
        cover (f_live && f_rise && !fs_cmd && !fs_rw && !fs_nib && fs_bit == 3'd7 && fs_byte == 2'd3
               && fs_rword == 32'hCAFE0042);
`elsif F_WRITES_ONLY
        cover (f_live && bus_we && fs_nib && fs_last == 2'd1 && bus_wdata[15:0] == 16'hC33C);   // two bytes on four lines
        cover (f_live && bus_we && !fs_nib && fs_last == 2'd0);     // a one-byte FIFO word written, on one line
        cover (f_live && bus_we && !fs_nib && fs_last == 2'd1 && bus_wdata[15:0] == 16'hA55A);   // two bytes, on one line
`else
        cover (f_live && bus_re);                                   // a read begins
        cover (f_live && bus_we && !fs_nib && fs_last == 2'd0);     // a one-byte FIFO word written, on one line
        cover (f_live && f_rise && !fs_cmd && !fs_rw && fs_bit == 3'd7
               && fs_out == 8'hA5);                                 // a byte read back, on one line
        cover (f_live && bus_we && fs_nib && fs_last == 2'd0 && bus_wdata[7:0] == 8'h3C);       // a byte written on four lines
        cover (f_live && f_rise && fs_nib && !fs_rw && fs_bit == 3'd4 && fs_out == 8'hA5);      // a byte read on four lines
`ifndef F_FILTER_OFF
        // a byte written on one line, and a byte read on four, with spikes on
        // every wire on the way
        cover (f_live && bus_we && !fs_nib && fs_last == 2'd0
               && f_n_sck == 2'd3 && f_n_csn == 2'd3 && f_n_mosi == 2'd3);
        cover (f_live && f_rise && fs_nib && !fs_rw && fs_bit == 3'd4 && fs_out == 8'hA5
               && f_n_sck != 2'd0 && f_n_csn != 2'd0 && f_n_dq != 2'd0);
`endif
`endif
    end
