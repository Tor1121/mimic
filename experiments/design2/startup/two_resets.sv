`timescale 1ns/1ps
`default_nettype none
module annotate;
    initial $sdf_annotate("trial.sdf", tb.user_project);
endmodule

`timescale 1ps/1ps
module tb;
    reg rst_n = 1;
    reg clk = 0;
    wire ena = 1;
    wire [7:0] ui = 1, pads = 0;
    wire [7:0] outputs, enable, drive;
    `include "timed.vh"
    `include "first.vh"

    localparam N = $bits(resets);
    // Tap N is the input of the first buffer. A separate wire per tap
    // keeps the event control independent of changes on the other bits.
    time arrived [0:N];
    genvar k;
    generate for (k = 0; k <= N; k = k + 1) begin : taps
        wire pin;
        if (k == N) assign pin = incoming;
        else assign pin = resets[k];
        initial begin
            wait (pin === 1'b0);
            arrived[k] = $time;
            @(pin);
            if (pin !== 1'b1 || $time < 100000)
                $fatal(1, "unexpected reset transition at tap %0d", k);
            @(pin);
            if (pin !== 1'b0 || $time < 200000)
                $fatal(1, "unexpected reset transition at tap %0d", k);
            arrived[k] = $time;
            @(pin);
            $fatal(1, "unexpected reset transition at tap %0d", k);
        end
    end endgenerate

    task automatic report(input time start);
        integer j;
        begin
            if ({incoming, resets} !== {(N+1){1'b0}} || ^{saved, outputs, enable, drive} === 1'bx)
                $fatal(1, "incomplete reset");
            $display("INPUT %0d %0d", start, arrived[N]-start);
            for (j = 0; j < N; j = j + 1)
                $display("SINK %0d %0d", j, arrived[j]-start);
            $display("ALL %0d", N);
        end
    endtask

    initial begin
        rst_n = 0;
        #100000 report(0);
        rst_n = 1;
        // Assertion is asynchronous. Release needs both stages of the
        // synchronizer. Stop the clock low before the second assertion.
        repeat (4) begin
            #10417 clk = 1;
            #10417 clk = 0;
        end
        #16664;
        if ({incoming, resets} !== {(N+1){1'b1}}) $fatal(1, "reset failed to release");
        rst_n = 0;
        #100000 report(200000);
        $finish;
    end
endmodule
`default_nettype wire
