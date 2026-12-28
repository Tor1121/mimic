// SPDX-License-Identifier: Apache-2.0
module compare(input clk, rst_n, sck, csn, mosi, filter,
               input [2:0] dq_in, input [31:0] bus_rdata,
               input [7:0] fifo_status, input [11:0] hostw, input [1:0] hostnib);
    wire miso, dq_out_en, bus_we, bus_re, load_read, sck_fall;
    wire [2:0] dq_out;
    wire [6:0] bus_addr;
    wire [31:0] bus_wdata;
    wire [43:0] other;
    wire we, re;
    wire rd_hold, rd_got, hold, got;
    mimic_spi gold(.*);
    variant changed(.rd_hold(hold), .rd_got(got), .miso(other[43]), .dq_out_en(other[42]), .dq_out(other[41:39]),
                    .bus_addr(other[38:32]), .bus_wdata(other[31:0]),
                    .bus_we(we), .bus_re(re), .*);

    reg [2:0] age = 0;
    reg prev_cs, settled, written;
    reg [2:0] flushed;
    initial assume (!rst_n);
    always @(posedge clk) begin
        if (!rst_n) begin
            age <= 0;
            written <= 0;
            prev_cs <= 1;
            settled <= 0;
            flushed <= 0;
        end else begin
            if (age < 7) age <= age + 1;
            prev_cs <= csn;
            flushed <= {flushed[1:0],settled};
            if (prev_cs == csn) settled <= 1;
`ifdef SELECT
            // Start in mode 0 until CS has two agreeing samples (the
            // reset history ends in high). No bus traffic can yet have
            // changed the filter or FIFO status.
            if (!settled)
                assume (!sck);
            if (!flushed[2]) assume (filter && fifo_status == 8'hf0);
`endif
`ifdef WORD
            // The falling edge cannot immediately follow the rise
            // completing a read command/word at specified SPI speeds.
            assume (!(load_read && sck_fall));
`endif
            assert ({miso,dq_out_en} == other[43:42]);
            // The pad mux hides the three auxiliary lines unless enabled.
            // Even the internal lines must agree after the first edge.
            if (dq_out_en || age != 0) assert (dq_out == other[41:39]);
            assert (bus_addr == other[38:32]);
            // A delayed store write can reuse data after bus_we drops.
            // Require equality forever from the first write, including
            // a possible extra strobe on the first clock.
            if (we || bus_we) written <= 1;
            if (written || we || bus_we) assert (bus_wdata == other[31:0]);
            if (age == 0) begin
                // A spurious first strobe can only access CTRL with zero.
                assert (bus_addr == 0 && bus_wdata == 0 && !bus_we && !bus_re);
            end else assert ({we,re} == {bus_we,bus_re});
            if (age < 3) assert (!bus_we && !bus_re);
        end
    end
endmodule
