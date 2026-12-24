// SPDX-License-Identifier: Apache-2.0
// Full package from reset. The host uses only CSn, SCK, MOSI and the clock.
// Keep four-state outputs intact through the text capture.
module pins;
    reg clk = 0;
    reg [3:0] drive, tape[0:`COUNT-1];
    wire [7:0] out, level, oe;
    integer i;
    `TOP chip (
        .clk(clk), .rst_n(drive[3]), .ena(1'b1), .ui_in({5'd0,drive[2:0]}),
        .uio_in(8'd0), .uo_out(out), .uio_out(level), .uio_oe(oe)
    );
    initial begin
        $readmemh("pins.hex", tape);
        for (i = 0; i < `COUNT; i = i+1) begin
            drive = tape[i];
            #1 clk = 1;
            #1 $display("pin %0d %02h%02h%02h", i, out, level, oe);
            #1 clk = 0;
        end
        $finish;
    end
endmodule
