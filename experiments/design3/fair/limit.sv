// SPDX-License-Identifier: Apache-2.0
// Reach both upper bounds starting at reset. No forcing or hierarchical writes.
`timescale 1ns/1ps
module limit;
    reg clk = 0, rst_n = 0, we = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0;
    always #5 clk = ~clk;
    mimic_core chip (.clk(clk), .rst_n(rst_n), .h_addr(address), .h_wdata(data),
        .h_we(we), .h_re(1'b0), .pads_in(16'b0));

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

    integer i, duplicate, n, count, last, lead, victim, skew;
    initial begin
        duplicate = $test$plusargs("duplicate");
        if (!$value$plusargs("first=%d", lead)) lead = 0;
        if (lead < 0 || lead > 3) $fatal(1,"invalid first machine");
        victim = duplicate ? lead : (lead + 3) % 4;
        skew = lead != 0 && !duplicate;
        repeat (2) @(negedge clk);
        rst_n = 1;
        write(7'h6b, 1);
        write(7'h1b, 0);
        write(7'h1c, 16'he000);          // after each swap, request again
        for (i=1; i<32; i=i+1) write(7'h1c, 0);
        write(7'h10, 16'h8020);          // push block
        write(7'h10, 16'ha042);          // nop
        write(7'h10, 16'he000);          // set pins, 0
        if (lead != 0) begin
            // One granted service first. The other three request a
            // clock later by delaying their NOP for a single clock.
            write(7'h0f, ((15 ^ (1 << lead)) << 8) | 1);
            write(7'h10, 16'ha142);      // nop [1]
        end
        for (i=0; i<4; i=i+1) begin
            write(7'h25 + 16*i, (5 << 26) | (27 << 5));
            write(7'h28 + 16*i, 1 << 29);
        end
        // One RX word into the address the host just selected. The
        // stream consumes the word at pc=1, then writes it at pc=2.
        write(7'h1b, 100);
        write(7'h1f, (1 << 31) | (101 << 16) | 100);
        address = 0;
        data = 15;
        we = 1;
        @(negedge clk);
        we = 0;
        repeat (3) @(negedge clk);
        if (chip.st_hold !== (lead == 0 ? 15 : 1 << lead) || chip.u_store.pg_sm !== lead ||
            chip.u_store.pg_word !== 0 || chip.u_store.refill !== 1)
            $fatal(1,"missing simultaneous request or refill, hold=%h word=%d refill=%b",
                   chip.st_hold, chip.u_store.pg_word, chip.u_store.refill);

        if (skew) begin
            @(negedge clk);
            if (chip.st_hold !== 15 || chip.u_store.pg_sm !== lead)
                $fatal(1,"the three late requests did not join");
        end
        if (duplicate) begin
            // A host directly on the core bus can leave an active load,
            // a queued repeat, and a sequencer write. This spacing is
            // deliberately faster than external SPI can generate.
            address = 7'h1d;
            data = lead << 8;
            we = 1;
            @(negedge clk);
            address = 7'h06;
            @(negedge clk);
            we = 0;
            if (chip.u_store.pend !== 15 || chip.sw_setup !== 1)
                $fatal(1,"missing duplicate or sequencer write");
        end
        count = 0;
        last = duplicate ? 496 : 397 - skew;
        for (n=0; n<last; n=n+1) begin
            if (we || chip.u_store.m_wen !== 0 || chip.u_store.pg_busy !== 1)
                $fatal(1,"unexpected host, memory or engine");
            if (chip.st_hold[victim] !== 1)
                $fatal(1,"premature release");
            if (chip.u_store.pg_sm !== ((lead + count) % 4))
                $fatal(1,"wrong machine at %d", n);
            if (chip.u_store.pg_jump) begin
                count = count + 1;
                if (n+1 != 1+99*count-skew) $fatal(1,"jump at %d", n+1);
                $display("finished %0d %0d", n+1, chip.u_store.pg_sm);
            end
            @(negedge clk);
        end
        if (count != (duplicate ? 5 : 4) || chip.st_hold[victim] !== 0)
            $fatal(1,"held too long");
        $display("last grant %0d release %0d",last-99,last);
        $finish;
    end
endmodule
