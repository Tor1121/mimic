// SPDX-License-Identifier: Apache-2.0
// External drive and completion markers only. The extra RTL monitor
// records the host traffic directly at the SPI receiver's output.
`timescale 1ps/1ps
`default_nettype none
module loaded;
    reg clk = 0;
    reg rst_n = 1;
    reg [15:0] pins;
    wire [7:0] levels, lower, oe;
    tt_um_tor1121_mimic dut(.clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in(pins[15:8]), .uio_in(pins[7:0]),
        .uo_out(levels), .uio_out(lower), .uio_oe(oe));

    reg [15:0] stream [0:65535];
    integer n, size;
    initial begin
        if (!$value$plusargs("size=%d", size) || size<1 || size>65536) $fatal(1,"Bad input length");
        $readmemh("pins.hex", stream, 0, size-1);
        rst_n = 0;
        for (n=-96; n<size; n=n+1) begin
            if (n==-32) rst_n = 1;
            pins = n<0 ? 16'h0100 : stream[n];
            #(n%3==1 ? 10416 : 10417);
`ifndef GATES
            if (n>=0) begin
                if (dut.bus_re !== 1'b0 || dut.bus_we === 1'bx) $fatal(1,"Unexpected host state");
                if (dut.bus_we) $display("WRITE %0d %02x %08x", n, dut.bus_addr, dut.bus_wdata);
            end
`endif
            clk = 1;
            #(n%3==0 ? 10416 : 10417);
            clk = 0;
            if (n>=0) begin
                if (^{levels,lower,oe} === 1'bx || lower || oe || levels[2:0])
                    $fatal(1,"Unknown or unexpected output at clock %0d",n);
                $display("PIN %0d %04x %02x",n,pins,levels);
            end
        end
        $finish;
    end
endmodule
`default_nettype wire
