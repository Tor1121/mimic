`timescale 1ns/1ps
module observe;
    initial begin
        $sdf_annotate("trial.sdf", tb.user_project);
        $audit();
        $display("AUDIT_DONE");
    end

    // Times in ps, including initial unknowns and intermediate transitions.
    always @(posedge tb.clk) $display("rise %.0f", $realtime * 1000);
    always @(tb.ui_in, tb.uio_in, tb.ena, tb.rst_n)
        $display("drive %.0f", $realtime * 1000);
    always @(tb.uo_out, tb.uio_out, tb.uio_oe)
        $display("pins %.0f %b %b %b", $realtime * 1000,
                 tb.uo_out, tb.uio_out, tb.uio_oe);
endmodule
