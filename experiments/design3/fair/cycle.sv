// SPDX-License-Identifier: Apache-2.0
// Same four programs as verif/formal/program/starvation.sv at 01ea0368.
// Warm the combinational MRX function's block-local variables before reset
// so the conservative VCD check can require even those to have known values.
`timescale 1ns/1ps
module cycle;
    reg clk = 0, rst_n = 0, we = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0;
    reg [15:0] pads = 0;
    wire [31:0] rdata;
    always #5 clk = ~clk;
    mimic_core chip (.clk(clk), .rst_n(rst_n), .h_addr(address), .h_wdata(data),
        .h_we(we), .h_re(1'b0), .pads_in(pads), .h_rdata(rdata));

    task write(input [6:0] addr, input [31:0] value);
        begin
            address = addr;
            data = value;
            we = 1;
            @(negedge clk);
            we = 0;
            repeat (4) @(negedge clk);
        end
    endtask

    integer i, fair, count, ticks;
    initial begin
        fair = $test$plusargs("fair");
        repeat (2) @(negedge clk);
        rst_n = 1;
        write(7'h69, 2);
        write(7'h1a, 32'h420);
        pads = 1;
        repeat (6) @(negedge clk);
        pads = 0;
        rst_n = 0;
        repeat (2) @(negedge clk);
        rst_n = 1;

        address = 7'h6b;
        @(negedge clk);
        if (rdata !== 0) $fatal(1,"policy at reset");
        if (fair) write(7'h6b,1);
        if (rdata !== fair) $fatal(1,"policy readback");
        write(7'h1b, 0);
        write(7'h1c, 16'he000);          // page 0, word 0 = SET PINS, 0
        write(7'h10, 16'he000);          // same instruction in all four machines
        for (i=0; i<4; i=i+1) begin
            write(7'h25 + 16*i, (5 << 26) | (27 << 5));
            write(7'h28 + 16*i, 1 << 29);
        end

        address = 0;
        data = 15;
        we = 1;
        @(negedge clk);
        we = 0;
        @(negedge clk);
        if (chip.st_hold !== 15 || chip.u_store.pg_sm !== 0 || chip.u_store.pg_word !== 0)
            $fatal(1,"simultaneous requests missing");
        count = 0;
        ticks = 0;
        $dumpfile("cycle.vcd");
        $dumpvars(0,chip);
        repeat (1200) begin
            if (we || chip.u_store.m_wen !== 0 || chip.u_store.pg_busy !== 1)
                $fatal(1,"host intervened, memory changed or store idle");
            if (!fair && (chip.st_hold[3:2] !== 3 || chip.u_store.pend[3:2] !== 3))
                $fatal(1,"old priority should still starve machines 2 and 3");
            if (chip.u_store.pg_jump) begin
                if (chip.u_store.pg_sm !== (count % (fair ? 4 : 2)))
                    $fatal(1,"unexpected grant at clock %d",ticks);
                count = count + 1;
                if (ticks + 1 != 99*count) $fatal(1,"service took extra clocks");
                $display("release %0d %0d",ticks+1,chip.u_store.pg_sm);
            end
            @(negedge clk);
            ticks = ticks + 1;
        end
        if (count != 12) $fatal(1,"wrong service count");
        $finish;
    end
endmodule
