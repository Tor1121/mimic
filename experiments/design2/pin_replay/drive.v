`timescale 1ps/1ps
`default_nettype none

module drive;
    localparam HALF = 10417, LEAD = 5000;
    integer fd, count, vectors, cases, index, rows, i, j, k, verified, checks, errors;
    reg check, previous;
    reg [15:0] rise, fall, expected, saved;
    reg [7:0] enables, saved_oe;
    wire [15:0] actual = {tb.uo_out, tb.uio_out} & 16'hf7ff;
    task automatic present(input [15:0] value);
        begin
            {tb.ui_in, tb.uio_in} = value;
        end
    endtask

    task automatic step(input [15:0] pos, input [15:0] neg);
        begin
            // Each record gives the falling sample first, then the next
            // rising sample. Inspect the previous outputs before the rise.
            #(HALF-LEAD) present(neg);
            #LEAD tb.clk = 0;
            #(HALF-LEAD) present(pos);
            #(LEAD-1);
            if (previous) begin
                checks = checks + 1;
                if (actual !== saved || tb.uio_oe !== saved_oe) begin
                    if (errors < 2)
                        $display("case %0d clock %0d expected %h/%h got %h/%h",
                                 i, checks, saved, saved_oe, actual, tb.uio_oe);
                    errors = errors + 1;
                end
            end
            #1 tb.clk = 1;
        end
    endtask

    initial begin
        fd = $fopen("vectors.txt", "r");
        if (fd == 0 || $fscanf(fd, "%d", cases) != 1 || cases < 1) $fatal(1);
        previous = 0;
        verified = 0;
        tb.clk = 0;
        tb.ena = 1;
        tb.rst_n = 0;
        present(16'h100);
`ifdef DELAYS
        $sdf_annotate("trial.sdf", tb.user_project);
        $audit();
        $display("AUDIT_DONE");
`endif
        for (i=0; i<cases; i=i+1) begin
            if ($fscanf(fd, "%d %d %d", index, rows, count) != 3 || index != i || rows < 1 || count < 1)
                $fatal(1);
            checks = 0;
            errors = 0;
            tb.rst_n = 0;
            repeat (12) step(16'h100, 16'h100);
            #5000 tb.rst_n = 1;
            #(HALF-5000) tb.clk = 0;
            #HALF tb.clk = 1;
            repeat (12) step(16'h100, 16'h100);
            for (j=0; j<rows; j=j+1) begin
                if ($fscanf(fd, "%d %h %h %d %h %h", vectors, rise, fall, check, expected, enables) != 6 ||
                    vectors < 1 || (previous && !check)) $fatal(1);
                for (k=0; k<vectors; k=k+1) begin
                    step(rise, fall);
                    previous = check;
                    saved = expected;
                    saved_oe = enables;
                end
            end
            step(rise, rise);
            previous = 0;
            if (checks != count || errors != 0)
                $display("FAIL case %0d, %0d/%0d checked, %0d errors", i, checks, count, errors);
            else begin
                $display("PASS case %0d, %0d checked", i, checks);
                verified = verified + 1;
            end
            $fflush();
        end
        if ($fscanf(fd, "%d", count) != 1 || count != -1 || verified != cases) $fatal(1);
        $display("All %0d cases passed", verified);
        $finish;
    end
endmodule

`default_nettype wire
