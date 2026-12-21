// Run the original and all single-edit receivers on the same digital pad.
// Each trace starts in reset. No sample rate changes during a trace.
`timescale 1ps/1ps
`default_nettype none
module outputs;
    reg clk = 1, rst_n = 1, on = 0, line = 0, take = 0;
    reg [1:0] rate = 0;
    reg sync0, sync1;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            sync0 <= 0;
            sync1 <= 0;
        end else begin
            sync0 <= line;
            sync1 <= sync0;
        end

    wire [2:0] pins [0:`COUNT];
    wire [31:0] number [0:`COUNT];
    `include "bank.vh"

    integer i, j, fd, tick, n, mode, half_period;
    reg mid, rise;
    reg [2:0] expected;
    reg [`COUNT:0] found = 0;

    initial begin
        fd = $fopen("inputs.txt", "r");
        if (!fd) $fatal(1, "no vectors");
        j = 0;
        while (!$feof(fd)) begin
            n = $fscanf(fd, "%d %d %d %d %d\n", mode, tick, mid, rise, expected);
            if (n != 5) $fatal(1, "bad sample");
            if (tick == 0) begin
                on = 0;
                rst_n = 0;
                line = 0;
                take = 0;
                rate = mode;
                half_period = mode == 0 ? 12500 : 10417;
                #10000 clk = 0;
                #10000 clk = 1;
                #1;
                rst_n = 1;
                on = 1;
            end
            if (mode != rate) $fatal(1, "rate change while on");
            // A ready reader consumes each valid bit on the next clock.
            take = pins[0][1];
`ifdef WAIT_FOR_READER
            if (mode == 0) take = 0;
`endif
            line = mid;
            #(half_period - 1) clk = 0;
            #1 line = rise;
            #(half_period - 1) clk = 1;
            #1;
            if (pins[0] !== expected)
                $fatal(1, "model mismatch %0d got %b expected %b", j, pins[0], expected);
            for (i = 1; i <= `COUNT; i = i+1) begin
                if (^pins[i] === 1'bx) $fatal(1, "unknown in edit %0d", number[i]);
                if (!found[i] && (pins[i][2:1] != expected[2:1] ||
                                 (expected[1] && pins[i][0] != expected[0]))) begin
                    $display("found %0d %0d %0d %0d", number[i], j, expected, pins[i]);
                    found[i] = 1;
                end
            end
            j = j+1;
        end
        $fclose(fd);
        $display("done %0d", j);
    end
endmodule
