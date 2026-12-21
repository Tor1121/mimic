// Observe the first available register value before the next clock can hide it.
// All observations use the core's public host port.
`timescale 1ns/1ps
`default_nettype none
module reset_check;
    reg clk = 0, rst_n = 1, we = 0, re = 0;
    reg [6:0] addr = 0;
    reg [31:0] data = 0;
    reg [15:0] pads = 0;
    wire [31:0] result;
    always #10 clk = !clk;
    mimic_core #(.N_SM(4), .LATCH(`STORAGE)) chip(
        .clk(clk), .rst_n(rst_n), .h_addr(addr), .h_we(we), .h_re(re),
        .h_wdata(data), .h_rdata(result), .pads_in(pads));

    task automatic read_reset;
        begin
            @(negedge clk);
            addr = 7'h0d; // PINS
            re = 1;
            #2 rst_n = 1;
            #3;
            if (result[30] !== 0)
                $fatal(1, "PINS[30] at release: %b, expected 0", result[30]);
            if (result[26] !== 0 || result[29:28] !== 0 || result[31] !== 0)
                $fatal(1, "unexpected virtual inputs at release: %h", result);
            @(posedge clk);
            #1;
            if (result[30] !== 0)
                $fatal(1, "PINS[30] after first clock: %b, expected 0", result[30]);
            @(negedge clk);
            addr = 7'h67;
            #1;
            if (result !== 0) $fatal(1, "PIN_MATCH_B after reset: %h", result);
            @(negedge clk);
            addr = 7'h69;
            #1;
            if (result !== 0) $fatal(1, "MRX_CLOCK after reset: %h", result);
            @(negedge clk);
            re = 0;
        end
    endtask

    initial begin
        #1 rst_n = 0;
        repeat (3) @(posedge clk);
        read_reset();
        // Exercise a real match. A stuck-low output must not pass.
        addr = 7'h67;
        data = 32'h0001_0000; // only bit zero matters
        we = 1;
        @(negedge clk);
        we = 0;
        data = 0;
        addr = 7'h0d;
        repeat (4) @(negedge clk);
        re = 1;
        #1;
        if (result[30] !== 1 || result[26] !== 0)
            $fatal(1, "one-bit address should match only B: %h", result);
        @(negedge clk);
        pads = 1;
        repeat (3) @(negedge clk);
        if (result[30] !== 0)
            $fatal(1, "one-bit address should miss B: %h", result);
        pads = 0;
        repeat (3) @(negedge clk);
        if (result[30] !== 1)
            $fatal(1, "one-bit address should match B again: %h", result);
        re = 0;
        #2 rst_n = 0;
        repeat (2) @(posedge clk);
        read_reset();
        $display("PASS first host read, one-bit mask and reset during match");
        $finish;
    end
endmodule
