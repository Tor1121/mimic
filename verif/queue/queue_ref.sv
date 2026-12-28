// Independent list semantics from registers.md (SHIFTCTRL, TXF/RXF,
// EXTCTRL) and isa.md (stall behaviour, both joins), one direction.
// Instantiate twice, exchanging join and other_join for RX.
// Use pre-edge capacity: a pop cannot rescue a rejected push, and
// an empty pop cannot bypass from the input. Clear wins over both.
// An entry at rank r emerges on successful pop r+1 unless cleared.
module queue_ref #(parameter D=4) (
    input clk, clear, join_this, other_join, push, pop,
    input [31:0] word_in,
    output reg [3:0] level,
    output empty, full,
    output reg [64*D-1:0] words
);
    wire [3:0] capacity = other_join ? 0 : join_this ? 2*D : D;
    assign empty = level == 0;
    assign full = level == capacity;
    wire take = pop && !empty;
    wire put = push && !full;
    wire [3:0] kept = level - take;
    integer i;
    always @(posedge clk) begin
        level <= clear ? 0 : kept + put;
        for (i=0; i<2*D; i=i+1) begin
            if (put && kept == i)
                words[i*32+:32] <= word_in;
            else if (take && i<2*D-1)
                words[i*32+:32] <= words >> (32*(i+1));
        end
    end
endmodule
