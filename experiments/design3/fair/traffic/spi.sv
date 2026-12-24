// SPDX-License-Identifier: Apache-2.0
// All digital pin samples, including malformed clocks and aborted words.
// Ignore the arbitrary outputs at time 1. Every strobe from time 2 on
// is emitted by a real transition of the receiver. A 17-state window
// contains both strobes of any pair closer together than 16 edges.
module wires(input wire clk, sck, csn, mosi, filter, input wire [2:0] dq_in,
             input wire [11:0] hostw, input wire [1:0] hostnib,
             input wire [7:0] fifo_status, input wire [31:0] bus_rdata);
    wire we, re;
    wire [6:0] addr;
    mimic_spi dut(.clk(clk), .rst_n(1'b1), .sck(sck), .csn(csn), .mosi(mosi),
                  .filter(filter), .dq_in(dq_in), .hostw(hostw), .hostnib(hostnib),
                  .fifo_status(fifo_status), .bus_rdata(bus_rdata),
                  .bus_we(we), .bus_re(re), .bus_addr(addr));
`ifdef HALF
    // For specified SCK rates, enforce both high and low dwell.
    // Allow any previous receiver state and either *fixed* filter.
    // Five prefix clocks flush the three samples and filter.
    localparam H = `HALF;
    localparam MINIMUM = 4*H;
    reg [4:0] observed = 0;
    reg previous, fixed_filter;
    reg [2:0] dwell = 0;
    always @(posedge clk) begin
        observed <= {observed[3:0],1'b1};
        previous <= sck;
        fixed_filter <= filter;
        if (observed[0] && previous!=sck)
            dwell <= H-1;
        else if (dwell!=0)
            dwell <= dwell-1;
    end
    always @* if (observed[0]) begin
        assume(filter==fixed_filter);
        if (dwell!=0) assume(sck==previous);
    end
    wire pulse = observed[4] && (we || re);
`else
    localparam MINIMUM = 4;
    reg started = 0;
    always @(posedge clk) started <= 1;
    wire pulse = started && (we || re);
`endif
    localparam OTHER = 4*MINIMUM;
    reg [OTHER-2:0] last = 0, long_word = 0;
    wire fifo = addr >= 32 && addr < 96 && addr[3:1]==3;
    always @(posedge clk) begin
        last <= {last[OTHER-3:0], pulse};
        long_word <= {long_word[OTHER-3:0], pulse && !fifo};
    end
    always @* if (pulse) begin
        assert(!(we && re));
        assert(last[MINIMUM-2:0]==0);
        assert(long_word==0);
        if (!fifo) assert(last==0);
    end
endmodule
