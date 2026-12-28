// SPDX-License-Identifier: Apache-2.0
module compare(input clk, rst_n, sck, csn, mosi, filter,
               input [2:0] dq_in, input [31:0] bus_rdata,
               input [7:0] fifo_status, input [11:0] hostw, input [1:0] hostnib);
    wire miso, dq_out_en, bus_we, bus_re;
    wire [2:0] dq_out;
    wire [6:0] bus_addr;
    wire [31:0] bus_wdata;
    wire [45:0] other;
    wire rd_hold, rd_got, hold, got;
    mimic_spi gold(.*);
    variant changed(.rd_hold(hold), .rd_got(got), .miso(other[45]), .dq_out_en(other[44]), .dq_out(other[43:41]),
                    .bus_we(other[40]), .bus_re(other[39]),
                    .bus_addr(other[38:32]), .bus_wdata(other[31:0]), .*);

    reg first = 1, second = 0;
    initial assume (!rst_n);
    always @(posedge clk) begin
        first <= !rst_n;
        second <= rst_n && first;
        if (rst_n) begin
`ifdef QUIET
            if (first) assume (!sck);
            if (first || second) assume (filter);
`endif
`ifdef LOAD
            // The host addresses CTRL, whose enable bits all reset low.
            if (first) begin
                assert (bus_addr == 0 && !bus_we && !bus_re);
                assume (bus_rdata == 0);
            end
`endif
            assert ({miso,dq_out_en,dq_out,bus_we,bus_re,bus_addr,bus_wdata} == other);
        end
    end
endmodule
