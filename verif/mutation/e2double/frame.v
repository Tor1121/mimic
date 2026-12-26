// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
module frame;
    reg clk = 0, rst_n = 0, cs = 1, sck = 0, mosi = 0, line = 0;
    wire [7:0] pins;
    always #10.417 clk = ~clk; // 48 MHz
    tt_um_tor1121_mimic dut (
        .clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in({5'd0, mosi, sck, cs}), .uo_out(pins),
        .uio_in({7'd0, line}), .uio_out(), .uio_oe());

    reg [31:0] result;
    task transfer(input [7:0] cmd, input [31:0] data);
        integer i, j;
        reg [7:0] octet;
        begin
            cs = 0;
            for (i = -1; i < 4; i = i + 1) begin
                octet = i < 0 ? cmd : data[8*i +: 8];
                for (j = 7; j >= 0; j = j - 1) begin
                    mosi = octet[j];
                    repeat (8) @(negedge clk);
                    if (i >= 0) result[8*i+j] = pins[3];
                    sck = 1;
                    repeat (8) @(negedge clk);
                    sck = 0;
                end
            end
            repeat (8) @(negedge clk);
            cs = 1;
            repeat (10) @(negedge clk);
        end
    endtask

    // One character per pad sample. Change midway between sampling edges.
    // Sample 63 reaches phase 23 with no midpoint and five alternations.
    // Retaining that partial preamble lets the final pulses fake a frame.
    localparam [74:0] noise = 75'b100001000000000000000010010000000000000001001000000000000000000000100000001;
    integer k;
    initial begin
        repeat (5) @(negedge clk);
        rst_n = 1;
        repeat (8) @(negedge clk);
        transfer(8'he9, 2);        // MRX_CLOCK tracking
        transfer(8'h9a, 'h420);    // Manchester, pair enabled on pad 0
        transfer(8'ha4, 'h209b);   // SM0 WAIT 1 GPIO 27 (frame)
        transfer(8'h21, 0);        // EXECCTRL.EXEC_STALLED
        if (result !== 32'h8001f000) $fatal(1, "WAIT did not arm");
        for (k = 74; k >= 0; k = k - 1) begin
            #5 line = noise[k];
            @(clk);
        end
        #5 line = 0;
        @(negedge clk);
        transfer(8'h21, 0);
        if (result !== 32'h8001f000) $fatal(1, "false frame: EXECCTRL=%h", result);
        // A clean alternating preamble followed by a repeated one releases WAIT.
        for (k = 0; k < 14; k = k + 1) begin
            #5 line = ~line;
            repeat (k % 5 < 3 ? 10 : 9) @(clk);
        end
        #5 line = 1;
        repeat (5) @(clk);
        #5 line = 0;
        repeat (5) @(clk);
        #5 line = 1;
        @(negedge clk);
        transfer(8'h21, 0);
        if (result !== 32'h0001f000) $fatal(1, "clean frame missed");
        $display("PASS noise EXECCTRL=8001f000, clean EXECCTRL=0001f000");
        $finish;
    end
endmodule
