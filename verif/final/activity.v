`timescale 1ns/1ps
module tb;
    reg clk, rst_n, ena;
    reg [7:0] ui_in, uio_in;
    wire [7:0] uo_out, uio_out, uio_oe;
    tt_um_tor1121_mimic user_project (.*);

    initial begin
        $dumpfile("pins.vcd");
        @(posedge rst_n);
        repeat (5) @(negedge clk);
        if ($test$plusargs("uart")) begin
            @(posedge uo_out[4]);
            @(negedge uo_out[4]); // first start bit
        end
        if ($test$plusargs("usb")) @(negedge uio_in[6]); // host SYNC
        $dumpvars(2, tb.user_project);
    end
endmodule
