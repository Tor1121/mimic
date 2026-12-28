// SPDX-License-Identifier: Apache-2.0
// Load one instruction through the register bus. Page zero reinstalls it.
`timescale 1ns/1ps
module starvation;
    reg clk = 0, rst_n = 0, we = 0;
    reg [15:0] pads = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0;
    always #5 clk = ~clk;
    mimic_core chip (
        .clk(clk), .rst_n(rst_n), .h_addr(address), .h_wdata(data),
        .h_we(we), .h_re(1'b0), .h_hold(1'b0), .h_got(1'b1), .pads_in(pads)
    );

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

    integer i;
    initial begin
        repeat (2) @(negedge clk);
        rst_n = 1;
        // Icarus includes static function temporaries in the VCD. Exercise
        // the tracking branch once so even its five scratch values are known.
        // Reset again before the original fixed-priority experiment.
        write(7'h69, 2);
        write(7'h1a, 32'h420);
        pads = 1;
        repeat (6) @(negedge clk);
        pads = 0;
        rst_n = 0;
        repeat (2) @(negedge clk);
        rst_n = 1;
        if (chip.mrx_clock !== 0 || chip.u_store.fair_pages !== 0)
            $fatal(1, "legacy configuration did not reset");
        write(7'h1b, 0);                 // STORE_PTR
        write(7'h1c, 16'he000);          // page 0, word 0 = SET PINS, 0
        write(7'h10, 16'he000);          // broadcast the same word at PC 0
        for (i=0; i<4; i=i+1) begin
            write(7'h25 + 16*i, (5 << 26) | (27 << 5)); // five page pins
            write(7'h28 + 16*i, 1 << 29);               // PAGES
        end
        write(0, 15);
        $dumpfile("store.vcd");
        $dumpvars(0,chip);
        repeat (640) begin
            @(negedge clk);
            if (we || chip.u_store.m_wen !== 0 || chip.st_hold[3:2] !== 3 ||
                chip.u_store.pend[3:2] !== 3 || chip.u_store.pg_busy !== 1)
                $fatal(1,"host intervened, memory changed or waiter escaped");
            if (chip.u_store.pg_jump) $display("service %d",chip.u_store.pg_sm);
        end
        $finish;
    end
endmodule
