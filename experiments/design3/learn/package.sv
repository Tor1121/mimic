// SPDX-License-Identifier: Apache-2.0
// Only public package connections. Three clocks span 62,500 ps.
`timescale 1ps/1ps
`default_nettype none
module teach_test;
    reg clk = 0, reset_n = 1;
    reg [15:0] pins;
    wire [7:0] out, lower, oe;
    `DUT chip(.clk(clk), .rst_n(reset_n), .ena(1'b1),
              .ui_in(pins[15:8]), .uio_in(pins[7:0]),
              .uo_out(out), .uio_out(lower), .uio_oe(oe));
    reg [15:0] stream [0:65535];
    integer clock_no = 0;
    integer launch = -1;
    integer setup, count, i;

    task automatic tick(input [15:0] levels);
        begin
            pins = levels;
            #(clock_no % 3 == 1 ? 10416 : 10417) clk = 1;
            #(clock_no % 3 == 0 ? 10416 : 10417) clk = 0;
            if (clock_no >= 128) begin
                if (^{out, lower, oe} === 1'bx || oe != 0 || lower != 0)
                    $fatal(1, "Unknown or driven input at clock %0d", clock_no);
                if (launch < 0 && out[2]) launch = clock_no;
                $display("PIN %04x %02x", pins, out);
            end
            clock_no = clock_no + 1;
        end
    endtask

    initial begin
        if (!$value$plusargs("setup=%d", setup) || !$value$plusargs("count=%d", count))
            $fatal(1, "Expected upload length and run length");
        if (setup < 10 || count < 100 || setup + count > 65536)
            $fatal(1, "Wrong input length");
        $readmemh("levels.hex", stream, 0, setup+count-1);
        reset_n = 0;
        repeat (96) tick(16'h0100);
        reset_n = 1;
        repeat (32) tick(16'h0100);
        for (i=0; i<setup; i=i+1) tick(stream[i]);
        if (launch < 0 || clock_no - launch > 48)
            $fatal(1, "No launch marker near last SPI word");
        // The pressure workers give us a clock origin at a public output.
        // Leave the already elapsed part of the idle interval undisturbed.
        for (i=clock_no-launch; i<count; i=i+1) tick(stream[setup+i]);
        $display("DONE %0d %0d", clock_no, launch);
        $finish;
    end
endmodule
`default_nettype wire
