// One instruction copies the frame indicator to a real output every clock.
// Only input and output pins of the top level are connected.
`timescale 1ns/1ps
`default_nettype none
module preamble_check;
    reg clk = 0, rst_n = 1, cs = 1, sck = 0, mosi = 0, line = 0;
    wire [7:0] pins;
    always #10.417 clk = !clk;
    `TOP chip(.clk(clk), .rst_n(rst_n), .ena(1'b1),
              .ui_in({5'b0, mosi, sck, cs}), .uio_in({1'b0, line, 6'b0}),
              .uo_out(pins), .uio_out(), .uio_oe());

    task automatic send(input integer width, input [39:0] tx);
        integer b;
        begin
            cs = 0;
            repeat (5) @(negedge clk);
            for (b = width-1; b >= 0; b = b-1) begin
                mosi = tx[b];
                repeat (5) @(negedge clk);
                sck = 1;
                repeat (5) @(negedge clk);
                sck = 0;
            end
            repeat (5) @(negedge clk);
            cs = 1;
            mosi = 0;
            repeat (8) @(negedge clk);
        end
    endtask

    integer fd, n, tick, scenario, count;
    reg before_rise, before_fall, expected;
    initial begin
        #1 rst_n = 0;
        repeat (8) @(negedge clk);
        rst_n = 1;
        repeat (12) @(negedge clk);
        `include "commands.vh"
        repeat (32) @(posedge clk);
        #1;
        fd = $fopen("samples.txt", "r");
        if (!fd) $fatal(1, "missing stimulus");
        count = 0;
        while (!$feof(fd)) begin
            n = $fscanf(fd, "%d %d %b %b %b\n", scenario, tick, before_fall, before_rise, expected);
            if (n != 5) $fatal(1, "incomplete stimulus");
            line = before_fall;
            @(negedge clk);
            #1 line = before_rise;
            @(posedge clk);
            #1;
            if (pins[4] !== expected)
                $fatal(1, "wave %0d clock %0d output 4 gave %b expected %b", scenario, tick, pins[4], expected);
            count = count + 1;
        end
        $fclose(fd);
        if (count != 6088) $fatal(1, "wrong clock count: %0d", count);
        $display("PASS six waves, %0d clocks at output 4", count);
        $finish;
    end
endmodule
