`default_nettype none
// Only used to get short examples, never for proving the bounds.
// One of two launch phases and enough bits to visit all tick offsets.
module example(input clk, input early);
    reg [3:0] age = 0;
    always @(posedge clk) if (age < 15) age <= age + 1;
    wire pulse = (age == 9 && early) || age == 10;
    spacing check(.clk(clk), .launch(pulse), .word(32'd1023));
endmodule
