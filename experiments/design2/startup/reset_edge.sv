`timescale 1ns/1ps
`default_nettype none
module annotate;
    initial $sdf_annotate("trial.sdf", tb.user_project);
endmodule

`timescale 1ps/1ps
module tb;
    reg rst_n = 1;
    wire clk = 0, ena = 1;
    wire [7:0] ui = 1, pads = 0;
    wire [7:0] outputs, enable, drive;
    `include "timed.vh"
    `include "first.vh"
    integer start, j;
    time first, received [0:5533];

    initial begin
        wait (incoming === 1'b0);
        first = $time;
        @(incoming);
        $fatal(1, "reset input changed again");
    end
    genvar i;
    generate for (i = 0; i < 5534; i = i + 1) begin : watch
        initial begin
            wait (resets[i] === 1'b0);
            received[i] = $time;
            @(resets[i]);
            $fatal(1, "reset input %0d changed again", i);
        end
    end endgenerate

    initial begin
        if (!$value$plusargs("start=%d", start)) $fatal(1, "start missing");
        if (start > 0) #(start);
        rst_n = 0;
        #100000;
        if (resets !== 5534'b0 || ^{saved, outputs, enable, drive} === 1'bx)
            $fatal(1, "incomplete reset");
        $display("INPUT %0d %0d", start, first-start);
        for (j = 0; j < 5534; j = j + 1)
            $display("SINK %0d %0d", j, received[j]-start);
        $display("ALL %0d", $bits(resets));
        $finish;
    end
endmodule
`default_nettype wire
