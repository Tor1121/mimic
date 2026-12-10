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
// nothing is lost if the host stops early.
//
// SCK, CSn and MOSI are sampled by clk: SCK must be no faster than clk/8.
//
// SPIKES. On a board the three wires run next to each other, and an edge on
// one puts a short spike on its neighbours. A spike on SCK that was taken for
// a clock edge would shift every later bit of the transaction. So SCK and CSn
// each go through a filter: the filtered level changes only when two samples
// in a row agree on the new level, which a spike shorter than one period of
// clk can never bring about (it is in one sample at the most). MOSI is taken
// one clock after SCK was first seen high, when a spike set off by that edge
// of SCK is over.
//
// The filter costs one clock, and MISO has none to give: at clk/8 the host
// reads it four clocks after SCK falls. So MISO does not wait for the filter.
// It shows the next bit as soon as SCK is seen low once, and goes back to the
// bit before if the samples after it say that was a spike. A host reads MISO
// only when SCK rises, so it never sees those two clocks.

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

    output wire [6:0]  bus_addr,
    output reg         bus_we,
    output reg         bus_re,
    output reg  [31:0] bus_wdata,
    input  wire [31:0] bus_rdata,

    input  wire [7:0]        fifo_status,
    input  wire [3*N_SM-1:0] hostw
);
    `include "mimic_regs.vh"

    // ------------------------------------------------------- synchronisers
    // Bit 0 of each is the stage that may go metastable; the others are
    // clean samples, [1] the newer one.
    reg [2:0] sck_s, csn_s;
    reg [1:0] mosi_s;
    reg       sck_f, csn_f;                            // the filtered levels, one clock ago
    // the filtered level now: the two clean samples if they agree, or else
    // what it was
    wire sck_now  = (sck_s[2] == sck_s[1]) ? sck_s[1] : sck_f;
    wire csn_now  = (csn_s[2] == csn_s[1]) ? csn_s[1] : csn_f;
    wire sck_rise =  sck_now && !sck_f;
    wire sck_fall = !sck_now &&  sck_f;
    wire selected = ~csn_now;
    wire mosi_q   = mosi_s[1];                         // sampled with the second high sample of SCK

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

    reg        miso_q;         // MISO: tx_shift[7], or the bit after it (see SPIKES)

    assign bus_addr = addr;
    assign miso     = miso_q;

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

    // what tx_shift becomes when SCK falls: the next bit, or at a byte
    // boundary the next byte
    wire [7:0] tx_next  = (bitcnt != 3'd0)  ? {tx_shift[6:0], 1'b0}
                        : (is_cmd || rw)    ? 8'd0
                        :                     rword[8*rd_byte +: 8];
    // SCK was high and one of its two newest samples is low: a falling
    // edge, or a spike
    wire       sck_low_seen = sck_f && !(sck_s[2] && sck_s[1]);

    wire [7:0] rx_byte  = {shift_in, mosi_q};
    wire       byte_end = sck_rise && (bitcnt == 3'd7);
    wire       word_end = byte_end && !is_cmd && (bytecnt == last_byte);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sck_s <= 3'b000;  csn_s <= 3'b111;  mosi_s <= 2'b00;
            sck_f <= 1'b0;  csn_f <= 1'b1;
            bitcnt <= 3'd0;  shift_in <= 7'd0;  is_cmd <= 1'b1;  rw <= 1'b0;
            addr <= 7'd0;  bytecnt <= 2'd0;  rword <= 32'd0;  load_read <= 1'b0;
            tx_shift <= 8'd0;  miso_q <= 1'b0;  bus_we <= 1'b0;  bus_re <= 1'b0;  bus_wdata <= 32'd0;
        end else begin
            sck_s  <= {sck_s[1:0], sck};
            csn_s  <= {csn_s[1:0], csn};
            mosi_s <= {mosi_s[0], mosi};
            sck_f  <= sck_now;
            csn_f  <= csn_now;
            miso_q <= !selected    ? fifo_status[7]       // as tx_shift, below
                    : sck_low_seen ? tx_next[7] : tx_shift[7];

            bus_we <= 1'b0;
            bus_re <= 1'b0;
            load_read <= 1'b0;

            if (load_read)
                rword <= bus_rdata;

            if (!selected) begin
                bitcnt <= 3'd0;
                is_cmd <= 1'b1;
                bytecnt <= 2'd0;
                rw <= 1'b0;
                tx_shift <= fifo_status;       // first byte out is the status
            end else begin
                if (sck_rise) begin
                    shift_in <= rx_byte[6:0];
                    bitcnt <= bitcnt + 3'd1;
                    // the first bit of a read word is being taken by the host:
                    // now the read has happened
                    if (!is_cmd && !rw && bitcnt == 3'd0 && bytecnt == 2'd0)
                        bus_re <= 1'b1;
                end

                if (byte_end) begin
                    if (is_cmd) begin
                        is_cmd <= 1'b0;
                        rw <= rx_byte[7];
                        addr <= rx_byte[6:0];
                        bytecnt <= 2'd0;
                        load_read <= ~rx_byte[7];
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
                        end else begin
                            load_read <= word_end;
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
