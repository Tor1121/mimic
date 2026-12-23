// SPDX-License-Identifier: Apache-2.0
// Read back the actual storage bits through the core's host read mux.
// Address, register contents and other bus inputs are arbitrary.
module pair(input [`OBSERVATIONS-1:0] observations);
    wire [6:0] h_addr;
    wire [31:0] bus_rdata;
    wire [3:0] dbg_rxstall, dbg_rxunder, dbg_txover, dbg_txstall, dbg_wdt;
    wire [7:0] irq;
    wire [127:0] xs, ys, isrs, osrs, configs;
    wire [23:0] ins, outs;
    wire [19:0] delays, pcs;
    wire [3:0] forced, phase, pending, blocked;
    wire [7:0] compat;
    edge_core dut(.*);
    always @* begin
        if (h_addr == 2)
            assert (bus_rdata == {dbg_wdt,dbg_txstall,4'b0,dbg_txover,
                                  4'b0,dbg_rxunder,4'b0,dbg_rxstall});
        if (h_addr == 4) assert (bus_rdata == irq);
    end
    genvar g;
    generate for (g=0; g<4; g=g+1) begin
        localparam integer BASE = 32 + 16*g;
        always @* begin
            if (h_addr == BASE+1)
                assert (bus_rdata == {forced[g] | (compat[6] & blocked[g]), configs[g*32 +: 31]});
            if (h_addr == BASE+3) assert (bus_rdata == pcs[g*5 +: 5]);
            if (h_addr == BASE+9) assert (bus_rdata == xs[g*32 +: 32]);
            if (h_addr == BASE+10) assert (bus_rdata == ys[g*32 +: 32]);
            if (h_addr == BASE+11) assert (bus_rdata == isrs[g*32 +: 32]);
            if (h_addr == BASE+12) assert (bus_rdata == osrs[g*32 +: 32]);
            if (h_addr == BASE+13)
                assert (bus_rdata == {4'b0,forced[g],phase[g],pending[g],4'b0,
                                      delays[g*5 +: 5],2'b0,outs[g*6 +: 6],2'b0,ins[g*6 +: 6]});
        end
    end endgenerate
endmodule
