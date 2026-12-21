// Any two sample streams. A write can select any supported receive mode
// on a rising edge while off, including the edge before starting a frame.
module compare(input clk, rst_n, on, line, line_s, take, write,
               input [31:0] word);
    reg [1:0] rate;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) rate <= 0;
        else if (write && !on) rate <= {word == 32'd2, word[0]};

    wire [2:0] gold, planted, high, other_high;
    wire [12:0] a, b;
    mimic_mrx clean(.clk(clk), .rst_n(rst_n), .on(on), .rate48(rate),
        .line(line), .line_s(line_s), .take(take),
        .frame(gold[2]), .valid(gold[1]), .bit_o(gold[0]),
        .n0(a[12]), .n1(a[11]), .prev(a[10]), .st(a[9:8]), .q(a[7:5]),
        .seen(a[4]), .alt(a[3:1]), .last(a[0]), .phase_hi(high));
    variant changed(.clk(clk), .rst_n(rst_n), .on(on), .rate48(rate),
        .line(line), .line_s(line_s), .take(take),
        .frame(planted[2]), .valid(planted[1]), .bit_o(planted[0]),
        .n0(b[12]), .n1(b[11]), .prev(b[10]), .st(b[9:8]), .q(b[7:5]),
        .seen(b[4]), .alt(b[3:1]), .last(b[0]), .phase_hi(other_high));

    reg phase = 0;
    reg [1:0] warm = 0;
    always @($global_clock) begin
        assume(clk == phase);
        phase <= !phase;
        if (warm < 2) begin
            assume(!rst_n);
            warm <= warm + 1;
        end else begin
            // Include bit_o even when valid is low.
            assert(gold == planted);
            assert(a == b);
            // IDLE starts the phase from scratch on its first transition.
            if (rate[1] && a[9:8] != 0) assert(high == other_high);
        end
    end
endmodule
