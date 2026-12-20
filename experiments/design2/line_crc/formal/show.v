`default_nettype none
// Two concrete streams only for finding examples. A single byte
// 0x35 and a pair 0xff 0xff give the two possible verdicts.
module show(input wire clk);
    (* anyconst *) reg pair;
    reg [10:0] t = 0;
    always @(posedge clk)
        if (t < 1700) t <= t + 1;
    wire [7:0] datum = pair ? 8'hff : 8'h35;
    wire [2:0] ix = (t - 40) >> 5;
    wire low = (8 <= t && t < 40) || (pair && 328 <= t && t < 360);
    wire line = !low && ((t < 40 || t >= 296) || datum[ix]);
    two device(.clk(clk), .line(line));
endmodule
