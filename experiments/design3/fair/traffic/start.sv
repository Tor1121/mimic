// SPDX-License-Identifier: Apache-2.0
// The pin-spacing proof discards a prefix of five frames to flush
// arbitrary synchronizer contents. No strobe can move into that prefix
// at reset. Drive all SPI pins and configuration inputs freely.
module startup(input wire clk,sck,csn,mosi,filter,input wire [2:0] dq_in,
               input wire [11:0] hostw,input wire [1:0] hostnib);
    reg running = 0;
    always @(posedge clk) running <= 1;
    wire we,re;
    mimic_spi spi(.clk(clk),.rst_n(running),.sck(sck),.csn(csn),.mosi(mosi),
                  .filter(filter),.dq_in(dq_in),.hostw(hostw),.hostnib(hostnib),
                  .fifo_status(8'b0),.bus_rdata(32'b0),.bus_we(we),.bus_re(re));
    always @* if (running) assert(!(we || re));
endmodule
