// SPDX-License-Identifier: Apache-2.0
// One scanline at the package. Time steps of 10417,10416,10417 ps
// give exactly three rising edges in every 62500 ps.
`timescale 1ps/1ps
`default_nettype none
module bench;
    reg clk = 0, reset_n = 1, cs = 1, sck = 0, mosi = 0;
    wire [7:0] dedicated, colour, oe;
    wire [15:0] pads = {dedicated[7:4], 1'b0, dedicated[2:0], colour};
    `DUT chip(.clk(clk), .rst_n(reset_n), .ena(1'b1),
              .ui_in({5'b0, mosi, sck, cs}), .uio_in(8'h00),
              .uo_out(dedicated), .uio_out(colour), .uio_oe(oe));

    integer clocks = 0, t = 0;
    task automatic tick;
        begin
            #(clocks % 3 == 1 ? 10416 : 10417) clk = 1;
            #(clocks % 3 == 0 ? 10416 : 10417) clk = 0;
            clocks = clocks + 1;
            if (reset_n && clocks > 128) begin
                if (^{pads, oe} === 1'bx)
                    $fatal(1, "X/Z at clock %0d", clocks);
                if (t != 0 || pads[10:8] != 0) begin
                    if (!cs || sck || mosi) $fatal(1, "SPI not idle at clock %0d", clocks);
                    $display("PIN %d %04h %02h", clocks, pads, oe);
                    t = t + 1;
                end
            end
        end
    endtask

    task automatic send(input integer count, input [263:0] data);
        integer i;
        begin
            cs = 0;
            repeat (8) tick();
            for (i = count - 1; i >= 0; i = i - 1) begin
                mosi = data[i];
                repeat (3) tick();
                sck = 1;
                repeat (3) tick();
                sck = 0;
            end
            cs = 1;
            mosi = 0;
            repeat (8) tick();
        end
    endtask

    initial begin
        reset_n = 0;
        repeat (96) tick();
        reset_n = 1;
        repeat (32) tick();
        `include "launch.vh"
        repeat (96) tick();
        $display("DONE %d", clocks);
        $finish;
    end
endmodule
`default_nettype wire
