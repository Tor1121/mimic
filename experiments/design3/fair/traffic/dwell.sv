// SPDX-License-Identifier: Apache-2.0
// All consecutive detected rises are at least L+H samples apart
// after the synchronizer prefix. No duty cycle or phase assumption.
module dwell(input wire clk, sck, csn, mosi, filter, input wire [2:0] dq_in);
    wire rise;
    mimic_spi dut(.clk(clk), .rst_n(1'b1), .sck(sck), .csn(csn), .mosi(mosi),
                  .filter(filter), .dq_in(dq_in), .hostw(12'd0), .hostnib(2'd0),
                  .fifo_status(8'd0), .bus_rdata(32'd0), .sck_rise(rise));

    localparam LOW = `LO;
    localparam HIGH = `HI;
    localparam G = LOW+HIGH;
    reg [4:0] seen=0;
    reg [G-1:0] history=0;
    reg prev, f;
    reg [3:0] left=0;
    always @(posedge clk) begin
        seen <= {seen[3:0],1'b1};
        prev <= sck;
        f <= filter;
        if (seen[0] && sck!=prev) left <= (sck ? HIGH : LOW)-1;
        else if (left!=0) left <= left-1;
        history <= {history[G-2:0], sample};
    end
    wire sample = (G==2 || seen[4]) && rise;
    generate if (G>2) begin: physical
        always @* if (seen[0]) begin
            assume(filter==f);
            if (left!=0) assume(prev==sck);
        end
    end endgenerate
    always @* if (sample) assert(history[G-2:0]==0);
endmodule
