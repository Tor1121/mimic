// SPDX-License-Identifier: Apache-2.0
// Observe the queue and single SRAM port during the first fifteen records.
`timescale 1ns/1ps
`default_nettype none
module observe_capture;
    reg clk=0, rst_n=0;
    reg [15:0] pins=0;
    reg [6:0] addr=0;
    reg wr=0;
    reg [31:0] data=0;
    wire [15:0] level;
    wire [7:0] oe;
    reg [127:0] tape [0:`COUNT-1], row;
    replay_top chip(.clk(clk), .rst_n(rst_n), .bus_addr(addr), .bus_we(wr),
        .bus_re(1'b0), .bus_wdata(data), .pads_in(pins), .pads_out(level), .pads_oe(oe));
    integer i;
    initial begin
        $readmemh("tape.hex",tape);
        repeat (3) begin #10 clk=1; #10 clk=0; end
        rst_n=1;
        #10 clk=1;
        for (i=0;i<`COUNT;i=i+1) begin
            #10 clk=0;
            row=tape[i];
            pins=row[15:0];
            wr=row[33];
            if (wr) begin addr=row[46:40]; data=row[79:48]; end
            #9;
            if (i>=`FIRST)
                $display("T %0d %h %h %h %h %h %h %h %h %h %h %h %h",i-`FIRST,
                    chip.dut.g_sm[3].sm_push,chip.dut.g_sm[3].sm_push_data,
                    chip.dut.g_sm[3].rxl,chip.dut.g_sm[3].host_pop,
                    chip.dut.g_sm[3].rx_rdata,chip.dut.u_store.rx_have,
                    chip.dut.u_store.f_page,chip.dut.u_store.refill,
                    chip.dut.u_store.pg_jump,chip.dut.u_store.m_wen,
                    chip.dut.u_store.m_addr,chip.dut.u_store.m_din);
            #1 clk=1;
            #1;
            if ({oe,level}!==row[103:80]) $fatal(1,"pin mismatch at %d",i);
        end
        $display("OK %0d",i);
        $finish;
    end
endmodule
`default_nettype wire
