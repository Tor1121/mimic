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
    reg [2:0] sck_s;
    reg [1:0] csn_s, mosi_s;
    wire sck_rise = (sck_s[2:1] == 2'b01);
    wire sck_fall = (sck_s[2:1] == 2'b10);
    wire selected = ~csn_s[1];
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

    assign bus_addr = addr;
    assign miso     = tx_shift[7];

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

    wire [7:0] rx_byte  = {shift_in, mosi_q};
    wire       byte_end = sck_rise && (bitcnt == 3'd7);
    wire       word_end = byte_end && !is_cmd && (bytecnt == last_byte);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sck_s <= 3'b000;  csn_s <= 2'b11;  mosi_s <= 2'b00;
            bitcnt <= 3'd0;  shift_in <= 7'd0;  is_cmd <= 1'b1;  rw <= 1'b0;
            addr <= 7'd0;  bytecnt <= 2'd0;  rword <= 32'd0;  load_read <= 1'b0;
            tx_shift <= 8'd0;  bus_we <= 1'b0;  bus_re <= 1'b0;  bus_wdata <= 32'd0;
        end else begin
            sck_s  <= {sck_s[1:0], sck};
            csn_s  <= {csn_s[0], csn};
            mosi_s <= {mosi_s[0], mosi};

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

                if (sck_fall) begin
                    if (bitcnt == 3'd0)        // a byte boundary: load the next byte
                        tx_shift <= (is_cmd || rw) ? 8'd0 : rword[8*rd_byte +: 8];
                    else
                        tx_shift <= {tx_shift[6:0], 1'b0};
                end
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
