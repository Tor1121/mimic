`default_nettype none
// Drive both clock edges. Check the sample order and every receiver
// register against the model. The second sample comes from two clocks ago.
module samples;
    reg clk = 0;
    reg ready = 0, first = 0, line = 0, take = 0;
    wire valid, value;
    mimic_mrx #(.SUPPORT_48(1)) rx(
        .clk(clk), .rate48(2'd2), .rst_n(ready), .on(1'b1),
        .line(line), .line_s(first), .take(take),
        .valid(valid), .bit_o(value), .frame()
    );

    integer count, i, start_at, period;
    reg [19:0] vectors [0:1023];
    reg sample;
    reg [15:0] expected;
    wire [15:0] state = {rx.phase_hi, rx.prev, rx.st, rx.q, rx.seen, rx.alt, rx.last, valid, value};
    reg [17:0] saved;
    integer bits = 0;
    initial begin
        if (!$value$plusargs("COUNT=%d", count) ||
            !$value$plusargs("START=%d", start_at) ||
            !$value$plusargs("PERIOD=%d", period)) $fatal(1, "Missing lengths");
        if (count > 1024 || start_at + period >= count) $fatal(1, "Bad lengths");
        $readmemh("samples.txt", vectors, 0, count - 1);
        #5 clk = 1;
        #5 clk = 0;
        #1 ready = 1;
        for (i = 0; i < count; i = i + 1) begin
            {first, sample, line, take, expected} = vectors[i];
            #1;
            if (rx.n1 !== sample) $fatal(1, "Sample order at clock %d", i);
            if (i == start_at && period > 0) saved = {rx.n0, rx.n1, state};
            if (i == start_at + period && period > 0) begin
                if ({rx.n0, rx.n1, state} !== saved) $fatal(1, "Cycle does not repeat");
                if (bits != 10) $fatal(1, "Missing bits");
            end
            if (take) begin
                if (valid !== 1) $fatal(1, "No bit available at clock %d", i);
                if (i >= start_at && i < start_at + period) bits = bits + 1;
            end
            #3 clk = 1;
            #1;
            if (state !== expected) $fatal(1, "Receiver state at clock %d", i);
            #4 clk = 0;
            #1;
        end
        if (period) $display("PASS %0d clocks, %0d reads per %0d clocks", count, bits, period);
        else $display("PASS %0d clocks", count);
        $finish;
    end
endmodule
