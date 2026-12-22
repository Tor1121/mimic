// Exercise the full poll, including the unused time after SCK edge 40.
// The old program runs separately as a negative control.
`timescale 1ps/1ps
`default_nettype none
module readback #(parameter integer HALF = 10417);
    reg clk = 0, rst_n = 1, cs = 1, sck = 0, mosi = 0, line = 0;
    wire ena = 1;
    wire [7:0] ui = {5'd0, mosi, sck, cs};
    wire [7:0] pads = {1'b0, line, 6'd0};
    wire [7:0] outputs, drive, enable;
    `include "connections.vh"

`ifdef RTL
    `define MEM chip.u_core.u_store.u_sram
`else
    `define MEM chip.\u_core.u_store.u_sram
`endif
    wire used = `MEM .A_MEN;
    wire rd = `MEM .A_REN;
    wire wr = `MEM .A_WEN;
    wire [9:0] addr = `MEM .A_ADDR;
    wire [15:0] data = `MEM .A_DIN;
    `undef MEM
    reg [1023:0] written = 0;
    reg legacy = 0, initializing = 0, initialized = 0;
    integer rises = 0, writes = 0, reads = 0, transfers = 0;
    integer early = 0, first_q = 0, first_x = 0, duration = 0;
    always #HALF clk = ~clk;

    always @(posedge clk) begin
        rises = rises + 1;
        if (^{used, rd, wr} === 1'bx || (used && (rd == wr || ^addr === 1'bx)))
            $fatal(1, "memory command at rise %0d", rises);
        if (used && wr) begin
            if (addr != writes || ^data === 1'bx ||
                ((initializing || addr == 34) && data != 0))
                $fatal(1, "write at rise %0d to %d of %h", rises, addr, data);
            written[addr] = 1;
            writes = writes + 1;
        end
        if (used && rd) begin
            // The first write refreshes the cached word at pointer zero.
            // Writing STORE_PTR refreshes it once more. Then 1 through 34.
            if (addr != (reads == 0 ? 0 : reads - 1))
                $fatal(1, "unexpected read %d at rise %0d", addr, rises);
            reads = reads + 1;
            if (!written[addr]) begin
                if (!legacy || addr != 34 || early != 0)
                    $fatal(1, "unwritten word %d at rise %0d", addr, rises);
                early = rises;
            end
        end
    end

    always @(clk) begin
        #1;
        if (rises > 0) begin
            if (^{clk, rst_n, ena, ui, pads, outputs[7:4], outputs[2:0], drive, enable} === 1'bx)
                $fatal(1, "pin at rise %0d", rises);
            if (^saved === 1'bx) begin
                if (early == 0) $fatal(1, "state at rise %0d", rises);
                if (first_q == 0) first_q = rises;
            end
            if (^outputs[3] === 1'bx) begin
                if (early == 0 || first_q == 0)
                    $fatal(1, "MISO at rise %0d", rises);
                if (first_x == 0) first_x = rises;
                if (clk) duration = duration + 1;
            end
        end
    end

    task automatic transfer(input integer length, input [39:0] tx,
                            input [31:0] value, input [31:0] mask);
        integer i;
        reg [31:0] answer;
        begin
            transfers = transfers + 1;
            cs = 0;
            #100000;
            answer = 0;
            for (i = length - 1; i >= 0; i = i - 1) begin
                mosi = tx[i];
                #100000;
                if (^outputs[3] === 1'bx) $fatal(1, "MISO on SCK at rise %0d", rises);
                sck = 1;
                answer = {answer[30:0], outputs[3]};
                #100000;
                sck = 0;
            end
            #100000;
            cs = 1;
            #200000;
            if ((answer & mask) !== (value & mask))
                $fatal(1, "request %h at rise %0d returned %h wanted %h mask %h",
                       tx, rises, answer, value, mask);
        end
    endtask

    initial begin
        legacy = $test$plusargs("legacy");
        rst_n = 0;
        #2000000;
        rst_n = 1;
        repeat (10) @(posedge clk);
        #5000;
`ifdef INITIALIZE
        initializing = 1;
        `include "initialize.vh"
        if (writes != 1024 || reads != 1 || !(&written))
            $fatal(1, "incomplete initialization");
        $display("INITIALIZED rises=%0d transfers=%0d writes=%0d reads=%0d", rises, transfers,
                 writes, reads);
        writes = 0;
        reads = 0;
        initializing = 0;
        initialized = 1;
`endif
        if (legacy || initialized) begin
            `include "legacy.vh"
        end else begin
            `include "guard.vh"
        end
        if (writes != ((legacy || initialized) ? 34 : 35) || reads != 36)
            $fatal(1, "writes %0d reads %0d", writes, reads);
        if (legacy) begin
            if (early == 0 || first_q <= early || first_x <= first_q || duration == 0 ||
                ^outputs[3] === 1'bx) $fatal(1, "missing read-ahead witness");
            $display("CONTROL word=34 read=%0d state=%0d miso=%0d duration=%0d", early,
                     first_q, first_x, duration);
        end else if (initialized) begin
            $display("PASS initialized rises=%0d transfers=%0d writes=%0d reads=%0d bits=%0d",
                     rises, transfers, writes, reads, $bits(saved));
        end else begin
            $display("PASS poll rises=%0d transfers=%0d writes=%0d reads=%0d bits=%0d",
                     rises, transfers, writes, reads, $bits(saved));
        end
        $finish;
    end
endmodule
`default_nettype wire
