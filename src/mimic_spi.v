// SPDX-License-Identifier: Apache-2.0
//
// mimic_spi: SPI slave (mode 0, MSB first) that turns host transactions into
// register-bus accesses.
//
//   byte 0 (MOSI): {W, ADDR[6:0]}     W = 1 write, 0 read
//          (MISO): status byte        {TX not full [3:0], RX not empty [3:0]}
//   then data, least significant byte first, repeated for as long as CSn is
//   low. Every word goes to the same register, so a FIFO or the instruction
//   memory can be streamed in one transaction.
//
// Bytes per word: 4, except IMEM_DATA (2) and the FIFO registers, which use
// the width selected per machine in SMx_EXTCTRL.HOSTW (4, 1 or 2).
//
// A write takes effect when its last byte has arrived. A read is prepared
// without side effects; the side effect (popping a FIFO word, advancing the
// memory pointer) happens when the host clocks the first bit of that word, so
// nothing is lost if the host stops early. Between the two, `rd_hold` tells the
// core that a copy is out: nobody else may take that word from an RX FIFO.
// `rd_got` says that there was a word to copy. Without it the word that arrives
// after a read of an empty FIFO would be removed unseen.
//
// SCK, CSn and MOSI are sampled by clk: SCK must be no faster than clk/8
// (clk/4 for a transaction that only writes: what limits the speed is MISO).
//
// Four data lines (SYSCFG.HOSTNIB_W, HOSTNIB_R). The data of a transaction
// with a FIFO register can travel four bits to an SCK cycle, the high half of
// each byte first. The command byte and the status byte stay on one line, and
// so does every other register, so a host can always reach SYSCFG.
//   write (HOSTNIB_W): bit k of the half byte on dq_in[k-1], bit 0 on MOSI
//                      (ui_in[5:2] at the top level)
//   read  (HOSTNIB_R): bit 3 on MISO, bits 2..0 on dq_out while dq_out_en
//                      (uo_out[3:0] at the top level)
//
// SPIKES (`filter`, on unless SYSCFG.HOSTFILT_OFF). On a board the wires
// run next to each other, and an edge on one puts a short spike on its
// neighbours. A spike on SCK taken for a clock edge shifts every later bit
// of the transaction; one on CSn begins the transaction again. So SCK and
// CSn each go through a filter: the filtered level changes only when two
// samples in a row agree on the new level, which a spike shorter than one
// period of clk cannot bring about (it is in one sample at the most). The
// data lines are taken one clock after SCK was first seen high, when a
// spike set off by that edge is over.
//
// The filter costs one clock, and the read data has none to give: at clk/8
// the host reads it four clocks after SCK falls. So MISO and dq_out do not
// wait for the filter. They show the next bit as soon as SCK is seen low
// once, and go back if the samples after it say that was a spike. A host
// reads them only when SCK rises, so it never sees those clocks. With the
// filter on, a transaction that only writes needs SCK at clk/6 or slower;
// with it off the port is as it was, clk/4.

`default_nettype none

module mimic_spi #(
    parameter N_SM = 4
) (
    input  wire        clk,
    input  wire        rst_n,

    input  wire        sck,
    input  wire        csn,
    input  wire        mosi,
    output wire        miso,
    input  wire [2:0]  dq_in,       // write data bits 3..1 of a half byte
    output wire [2:0]  dq_out,      // read data bits 2..0 of a half byte
    output wire        dq_out_en,   // dq_out is read data now

    output wire [6:0]  bus_addr,
    output reg         bus_we,
    output reg         bus_re,
    output reg         rd_hold,     // a word has been copied and not removed yet
    output reg         rd_got,      // RX FIFO: it held a word when it was copied
    output reg  [31:0] bus_wdata,
    input  wire [31:0] bus_rdata,

    input  wire [7:0]        fifo_status,
    input  wire [3*N_SM-1:0] hostw,
    input  wire [1:0]        hostnib,    // four data lines: {reads, writes}
    input  wire              filter      // SCK and CSn need two samples alike
);
    `include "mimic_regs.vh"

    // ------------------------------------------------------- synchronisers
    // Bit 0 of sck_s and csn_s is the stage that may go metastable; the
    // others are clean samples, [1] the newer one.
    reg [2:0] sck_s, csn_s;
    reg [1:0] mosi_s;
    reg [5:0] dq_s;                 // {second stage [2:0], first stage [2:0]}
    reg       sck_f, csn_f;         // the levels as taken, one clock ago
    // the level now: the newer clean sample; with the filter, only if the
    // older one agrees, or else what it was
    wire sck_now  = (!filter || sck_s[2] == sck_s[1]) ? sck_s[1] : sck_f;
    wire csn_now  = (!filter || csn_s[2] == csn_s[1]) ? csn_s[1] : csn_f;
    wire sck_rise =  sck_now && !sck_f;
    wire sck_fall = !sck_now &&  sck_f;
    wire selected = ~csn_now;
    wire mosi_q   = mosi_s[1];

    // ---------------------------------------------------------------- state
    reg [2:0]  bitcnt;
    reg [6:0]  shift_in;
    reg        is_cmd;         // receiving the command byte
    reg        rw;             // 1: write transaction
    reg [6:0]  addr;
    reg [1:0]  bytecnt;        // byte position inside the current word
    reg [31:0] rword;          // read data, captured without side effects
    reg        load_read;      // capture bus_rdata into rword in this cycle
    reg [7:0]  tx_shift;
    reg [3:0]  rd_q;           // the read lines: tx_shift[7:4], or what comes after (see SPIKES)

    assign bus_addr = addr;
    assign miso     = rd_q[3];

    // ------------------------------------------------- bytes per word here
    wire [6:0] sm_rel   = addr - A_SM_BASE;
    wire [2:0] sm_index = sm_rel[6:4];
    wire       is_fifo  = (addr >= A_SM_BASE) && (sm_index < N_SM)
                          && (sm_rel[3:0] == A_SM_TXF || sm_rel[3:0] == A_SM_RXF);
    wire [1:0] hw       = hostw[3*sm_index[1:0] +: 2];
    wire       rx_top   = hostw[3*sm_index[1:0] + 2];
    wire [1:0] wcode    = is_fifo ? hw : (addr == A_IMEM_DATA) ? 2'd2 : 2'd0;
    wire [1:0] last_byte = (wcode == 2'd1) ? 2'd0 : (wcode == 2'd2) ? 2'd1 : 2'd3;
    // A narrow read of a FIFO takes the low bytes of the word, or the top ones
    // when HOSTRX_TOP is set (data shifted in from the left ends up there).
    wire [1:0] rd_first = (is_fifo && rx_top) ? ~last_byte : 2'd0;
    wire [1:0] rd_byte  = rd_first + bytecnt;

    // Four data lines: only in the data of a FIFO register's transaction.
    wire       nib      = !is_cmd && is_fifo && (rw ? hostnib[0] : hostnib[1]);
    wire [7:0] rx_byte  = nib ? {shift_in[3:0], dq_s[5:3], mosi_q} : {shift_in, mosi_q};
    wire       byte_end = sck_rise && (nib ? bitcnt[2] : (bitcnt == 3'd7));
    assign dq_out    = rd_q[2:0];
    assign dq_out_en = selected && nib && !rw;
    wire       word_end = byte_end && !is_cmd && (bytecnt == last_byte);
    // what tx_shift becomes when SCK falls: the next bit or half byte, or
    // at a byte boundary the next byte
    wire [7:0] tx_next  = (bitcnt != 3'd0)  ? (nib ? {tx_shift[3:0], 4'b0000} : {tx_shift[6:0], 1'b0})
                        : (is_cmd || rw)    ? 8'd0
                        :                     rword[8*rd_byte +: 8];
    // SCK was high and one of its two newest samples is low: a falling
    // edge, or (with the filter) a spike
    wire       sck_low_seen = sck_f && !(sck_s[2] && sck_s[1]);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sck_s <= 3'b000;  csn_s <= 3'b111;  mosi_s <= 2'b00;  dq_s <= 6'd0;
            sck_f <= 1'b0;  csn_f <= 1'b1;  rd_q <= 4'd0;
            bitcnt <= 3'd0;  shift_in <= 7'd0;  is_cmd <= 1'b1;  rw <= 1'b0;
            addr <= 7'd0;  bytecnt <= 2'd0;  rword <= 32'd0;  load_read <= 1'b0;
            tx_shift <= 8'd0;  bus_we <= 1'b0;  bus_re <= 1'b0;  bus_wdata <= 32'd0;
            rd_hold <= 1'b0;  rd_got <= 1'b0;
        end else begin
            sck_s  <= {sck_s[1:0], sck};
            csn_s  <= {csn_s[1:0], csn};
            mosi_s <= {mosi_s[0], mosi};
            dq_s   <= {dq_s[2:0], dq_in};
            sck_f  <= sck_now;
            csn_f  <= csn_now;
            rd_q   <= !selected    ? fifo_status[7:4]     // as tx_shift, below
                    : sck_low_seen ? tx_next[7:4] : tx_shift[7:4];

            bus_we <= 1'b0;
            bus_re <= 1'b0;
            load_read <= 1'b0;

            if (load_read) begin
                rword <= bus_rdata;
                rd_got <= fifo_status[{1'b0, sm_index[1:0]}];
            end

            if (!selected) begin
                rd_hold <= 1'b0;
                bitcnt <= 3'd0;
                is_cmd <= 1'b1;
                bytecnt <= 2'd0;
                rw <= 1'b0;
                tx_shift <= fifo_status;       // first byte out is the status
            end else begin
                if (sck_rise) begin
                    shift_in <= rx_byte[6:0];
                    bitcnt <= nib ? {~bitcnt[2], 2'b00} : bitcnt + 3'd1;
                    // the first bit of a read word is being taken by the host:
                    // now the read has happened
                    if (!is_cmd && !rw && bitcnt == 3'd0 && bytecnt == 2'd0) begin
                        bus_re <= 1'b1;
                        rd_hold <= 1'b0;
                    end
                end

                if (byte_end) begin
                    if (is_cmd) begin
                        is_cmd <= 1'b0;
                        rw <= rx_byte[7];
                        addr <= rx_byte[6:0];
                        bytecnt <= 2'd0;
                        load_read <= ~rx_byte[7];
                        rd_hold <= ~rx_byte[7];
                    end else begin
                        if (rw) begin
                            // A word narrower than 32 bits is repeated to fill
                            // the register, as a narrow bus write is on the
                            // RP2040: the data is then at whichever end the
                            // program shifts out of.
                            case (bytecnt)
                                2'd0: bus_wdata <= {4{rx_byte}};
                                2'd1: begin bus_wdata[15:8] <= rx_byte;  bus_wdata[31:24] <= rx_byte; end
                                2'd2: bus_wdata[23:16] <= rx_byte;
                                2'd3: bus_wdata[31:24] <= rx_byte;
                            endcase
                            bus_we <= word_end;
                        end else if (word_end) begin
                            load_read <= 1'b1;
                            rd_hold <= 1'b1;
                        end
                        bytecnt <= word_end ? 2'd0 : bytecnt + 2'd1;
                    end
                end

                if (sck_fall)
                    tx_shift <= tx_next;
            end
        end
    end

`ifdef FORMAL
    // The block against a description of the protocol written from the pins:
    // verif/formal/spi_props.vh, proven by verif/formal/spi.sby.
    `include "spi_props.vh"
`endif
endmodule

`default_nettype wire
