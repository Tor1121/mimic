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
// the register contents returned, the FIFO word widths.
//
// THE SPIKES. What the block sees on each pin is what the master sends,
// turned over in any sample the solver likes ("a spike"), under these rules:
//   - SCK and chip select: never in two samples in a row, and not in the
//     sample before, the sample of, or the sample after a real change of that
//     wire. (A spike right at an edge is that edge one clock early or late,
//     which the free timing of the master covers already; the proof is run
//     with one clock less in each half period than the documented limit.)
//   - MOSI: anywhere but the one sample the block reads, the one after the
//     sample in which SCK is first high.
//
// THE SHADOW follows what the master sends, before the spikes and not the
// block's synchronised copies, and says what a transaction means: command
// byte, address, words of one, two or four bytes, least significant byte
// first.
//
// THE THEOREMS (section 3):
//   - a write strobe comes once for every complete word, within four clocks
//     of the SCK edge that completes it, with that word's address and data (a
//     narrow word repeated to fill 32 bits), and never otherwise;
//   - a read strobe comes once for every word read, within four clocks of
//     the SCK edge that takes the word's first bit, and never otherwise;
//   - at every rising SCK edge MISO carries the right bit: the status byte
//     during the command, the register's content during a read (as it was
//     before the read's side effect; narrow FIFO words from the low or the
//     top end), zero during a write.
//
// THE GLUE (section 4) relates the block's registers to the shadow three
// clocks earlier. These are assertions too: they are proven, not assumed, and exist
// to make the theorems inductive.

`ifndef F_MIN_HALF
`define F_MIN_HALF 3
`endif

    // ------------------------------------------------------------------
    // 1. The master
    // ------------------------------------------------------------------
    reg        f_past = 1'b0;
    reg [2:0]  f_t = 3'd0;                          // clocks since reset, saturating
    // The spikes are free; what the master sends is the pin without them.
    wire       f_spk_sck = $anyseq, f_spk_csn = $anyseq, f_spk_mosi = $anyseq;
    wire       f_sck  = sck  ^ f_spk_sck;
    wire       f_csn  = csn  ^ f_spk_csn;
    wire       f_mosi = mosi ^ f_spk_mosi;
    reg [3:0]  f_sck_h = 4'b0000;                   // the master's SCK as it was 1 to 4 clocks ago
    reg [3:0]  f_csn_h = 4'b1111;
    reg [1:0]  f_mosi_h = 2'b00;
    reg [2:0]  f_xsck_h = 3'b000, f_xcsn_h = 3'b000;     // the spikes, 1 to 3 clocks ago
    reg [1:0]  f_xmosi_h = 2'b00;
    reg [2:0]  f_since_sck = 3'd7, f_since_csn = 3'd7;   // clocks since the last change
    reg [3*N_SM-1:0] f_hostw_p;
    reg [31:0] f_rdata_p;
    reg [6:0]  f_addr_p;
    reg        f_strobe_p = 1'b0;

    wire f_sck_changed = f_sck != f_sck_h[0];
    wire f_csn_changed = f_csn != f_csn_h[0];

    initial assume (!rst_n);
    always @(posedge clk) begin
        f_past <= 1'b1;
        if (f_t != 3'd7) f_t <= f_t + 3'd1;
        f_sck_h  <= {f_sck_h[2:0], f_sck};
        f_csn_h  <= {f_csn_h[2:0], f_csn};
        f_mosi_h <= {f_mosi_h[0], f_mosi};
        f_xsck_h  <= {f_xsck_h[1:0], f_spk_sck};
        f_xcsn_h  <= {f_xcsn_h[1:0], f_spk_csn};
        f_xmosi_h <= {f_xmosi_h[0], f_spk_mosi};
        f_since_sck <= f_sck_changed ? 3'd1 : (f_since_sck == 3'd7 ? 3'd7 : f_since_sck + 3'd1);
        f_since_csn <= f_csn_changed ? 3'd1 : (f_since_csn == 3'd7 ? 3'd7 : f_since_csn + 3'd1);
        f_hostw_p <= hostw;  f_rdata_p <= bus_rdata;  f_addr_p <= bus_addr;
        f_strobe_p <= bus_we || bus_re;
    end

    always @(*) begin
        if (f_past) assume (rst_n);
        if (f_t < 3'd4) assume (f_csn && !f_sck && !f_mosi);     // idle through and just after reset
        if (f_t < 3'd4) assume (!f_spk_sck && !f_spk_csn && !f_spk_mosi);
        if (f_csn && f_csn_h[0]) assume (!f_sck);               // SCK rests low
        if (f_sck_changed)
            assume (f_since_sck >= `F_MIN_HALF && f_since_csn >= `F_MIN_HALF && !f_csn && !f_csn_h[0]);
        if (f_csn_changed)
            assume (f_since_sck >= `F_MIN_HALF && f_since_csn >= `F_MIN_HALF && !f_sck && !f_sck_h[0]);
        if (f_mosi != f_mosi_h[0]) assume (!f_sck && !f_sck_h[0]);
        // the spikes
        assume (!(f_spk_sck && f_xsck_h[0]));                   // never two samples in a row
        assume (!(f_spk_csn && f_xcsn_h[0]));
        if (f_sck_changed) assume (!f_spk_sck && !f_xsck_h[0]); // not at a real change, nor just before
        if (f_csn_changed) assume (!f_spk_csn && !f_xcsn_h[0]);
        if (f_since_sck == 3'd1) assume (!f_spk_sck);           // nor just after
        if (f_since_csn == 3'd1) assume (!f_spk_csn);
        if (f_sck_h[0] && !f_sck_h[1]) assume (!f_spk_mosi);    // MOSI: not in the sample the block reads
        if (f_past) assume (hostw == f_hostw_p);            // widths do not change under a transaction
        // A register's content changes only through a host access, or
        // because another register is addressed: what is read is what was
        // there.
        if (f_past && !f_strobe_p && bus_addr == f_addr_p) assume (bus_rdata == f_rdata_p);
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
    reg [7:0]  fs_status = 8'd0;

    wire [7:0] fs_rx   = {fs_shift, f_mosi};
    wire [1:0] fs_last = f_last_byte(fs_addr, hostw);
    wire       fs_byte_end = f_rise && fs_bit == 3'd7;
    wire       fs_word_end = fs_byte_end && !fs_cmd && fs_byte == fs_last;
    wire [31:0] fs_word = (fs_last == 2'd0) ? {4{fs_rx}}
                        : (fs_last == 2'd1) ? {2{fs_rx, fs_low[7:0]}}
                        :                     {fs_rx, fs_low};
    wire       fs_first_read_bit = f_rise && !fs_cmd && !fs_rw && fs_bit == 3'd0 && fs_byte == 2'd0;
    wire [31:0] fs_rnow  = fs_first_read_bit ? bus_rdata : fs_rword;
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
        if (f_csn_h[2]) fs_status <= fifo_status;       // taken three clocks after chip select falls

        if (f_csn) begin
            fs_bit <= 3'd0;  fs_cmd <= 1'b1;  fs_byte <= 2'd0;  fs_rw <= 1'b0;
        end else if (f_rise) begin
            fs_shift <= fs_rx[6:0];
            fs_bit <= fs_bit + 3'd1;
            if (fs_first_read_bit) fs_rword <= bus_rdata;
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
            if (f_w_due) assert (f_w_age <= 2'd3);                  // and within four clocks
            if (f_write_event) assert (!f_w_due || bus_we);         // never two outstanding

            // a read strobe: only for a word whose first bit has been taken
            if (bus_re) assert (f_r_due && bus_addr == f_r_addr);
            if (f_r_due) assert (f_r_age <= 2'd3);
            if (f_read_event) assert (!f_r_due || bus_re);

            assert (!(bus_we && bus_re));

            // what the master samples
            if (f_rise) assert (miso == fs_out[3'd7 - fs_bit]);
        end
    end

    // ------------------------------------------------------------------
    // 4. The glue: the block is the shadow, three clocks later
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

    wire [2:0]  fd_bit;
    wire        fd_cmd, fd_rw;
    wire [6:0]  fd_addr, fd_shift;
    wire [1:0]  fd_byte;
    wire [23:0] fd_low;
    assign {fd_bit, fd_cmd, fd_rw, fd_addr, fd_byte, fd_shift, fd_low} = fs_d3;

    // the byte the block is sending now, by its own registers
    wire [7:0] f_cur = is_cmd ? fs_status : rw ? 8'd0 : rword[8*rd_byte +: 8];

    always @(*) begin
        if (f_live) begin
            // the synchronisers hold the harness's samples, spikes and all,
            // and the filters hold what the master sent, without them
            assert (sck_s == (f_sck_h[2:0] ^ f_xsck_h));
            assert (csn_s == (f_csn_h[2:0] ^ f_xcsn_h));
            assert (mosi_s == (f_mosi_h ^ f_xmosi_h));
            assert (sck_f == f_sck_h[3]);
            assert (csn_f == f_csn_h[3]);
            assert (sck_now == f_sck_h[2]);
            assert (csn_now == f_csn_h[2]);
            // the timers agree with the history
            assert ((f_since_sck == 3'd1) == (f_sck_h[0] != f_sck_h[1]));
            assert ((f_since_sck == 3'd2) == (f_sck_h[0] == f_sck_h[1] && f_sck_h[1] != f_sck_h[2]));
            assert ((f_since_csn == 3'd1) == (f_csn_h[0] != f_csn_h[1]));
            assert ((f_since_csn == 3'd2) == (f_csn_h[0] == f_csn_h[1] && f_csn_h[1] != f_csn_h[2]));
            assert (f_since_sck != 3'd0 && f_since_csn != 3'd0);
            if (f_csn_h[0] && f_csn_h[1]) assert (!f_sck_h[0]);

            // the shadow's own state is one a transaction can be in
            if (fs_cmd) assert (!fs_rw && fs_byte == 2'd0);
            if (!fs_cmd) assert (fs_byte <= fs_last);

            // control state
            assert (bitcnt == fd_bit);
            assert (is_cmd == fd_cmd);
            assert (rw == fd_rw);
            assert (addr == fd_addr);
            assert (bytecnt == fd_byte);
            assert (shift_in == fd_shift);

            // strobes are the shadow's events, four clocks on
            assert (bus_we == f_wev[3]);
            assert (bus_re == f_rev[3]);
            assert (load_read == f_lev[3]);
            assert (f_w_due == (|f_wev));
            assert (f_r_due == (|f_rev));

            // a word being written, as far as it has come
            if (!fd_cmd && fd_rw) begin
                if (fd_byte == 2'd1) assert (bus_wdata == {4{fd_low[7:0]}});
                if (fd_byte == 2'd2) assert (bus_wdata == {2{fd_low[15:0]}});
                if (fd_byte == 2'd3) assert (bus_wdata == {fd_low[15:8], fd_low[23:0]});
            end

            // a word being read: captured in time, and the one the shadow means
            if (!fs_cmd && !fs_rw && fs_bit == 3'd0 && fs_byte == 2'd0 && f_rise_h[4:0] == 5'd0)
                assert (rword == bus_rdata && !load_read && !f_lev[2] && !f_lev[1] && !f_lev[0]);
            if (!fs_cmd && !fs_rw && !(fs_bit == 3'd0 && fs_byte == 2'd0))
                assert (rword == fs_rword);

            // the output shift register
            if (csn_now) begin
                if (f_csn_h[3]) assert (tx_shift == fs_status);     // from the second idle clock on
            end else if (!sck_f)
                assert (tx_shift == (f_cur << bitcnt));
            else if (bitcnt != 3'd0)
                assert (tx_shift == (f_cur << (bitcnt - 3'd1)));
            else
                assert (!is_cmd);                   // SCK high after a whole byte: not the command's start
        end
    end

    // ------------------------------------------------------------------
    // 5. The rules allow real traffic
    // ------------------------------------------------------------------
    reg [1:0] f_n_sck = 2'd0, f_n_csn = 2'd0, f_n_mosi = 2'd0;      // spikes since chip select fell, up to 3
    always @(posedge clk) begin
        if (f_csn) begin
            f_n_sck <= 2'd0;  f_n_csn <= 2'd0;  f_n_mosi <= 2'd0;
        end else begin
            if (f_spk_sck  && f_n_sck  != 2'd3) f_n_sck  <= f_n_sck  + 2'd1;
            if (f_spk_csn  && f_n_csn  != 2'd3) f_n_csn  <= f_n_csn  + 2'd1;
            if (f_spk_mosi && f_n_mosi != 2'd3) f_n_mosi <= f_n_mosi + 2'd1;
        end
    end
    always @(posedge clk) begin
`ifdef F_DEEP_COVER
        // whole 32-bit words: some 250 clocks deep, run by hand (task "deep")
        cover (f_live && bus_we && fs_last == 2'd3 && bus_wdata == 32'h12345678);
        cover (f_live && f_rise && !fs_cmd && !fs_rw && fs_bit == 3'd7 && fs_byte == 2'd3
               && fs_rword == 32'hCAFE0042);
`else
        cover (f_live && bus_re);                                   // a read begins
        // a byte written with spikes on all three wires on the way
        cover (f_live && bus_we && fs_last == 2'd0 && f_n_sck == 2'd3 && f_n_csn == 2'd3 && f_n_mosi == 2'd3);
        cover (f_live && bus_we && fs_last == 2'd0);                // a one-byte FIFO word written
        cover (f_live && f_rise && !fs_cmd && !fs_rw && fs_bit == 3'd7
               && fs_out == 8'hA5);                                 // a byte read back
`endif
    end
