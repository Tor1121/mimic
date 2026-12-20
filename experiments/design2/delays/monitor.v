`timescale 1ns/1ps
module monitor;
    integer stream;
    initial begin
        stream = $fopen("ports.log", "w");
`ifdef DELAYS
        $sdf_annotate("trial.sdf", tb.user_project);
        $audit();
        $display("AUDIT_DONE");
`endif
    end
    // Inputs are stable before each rising edge. Observe both half cycles
    // while the Ethernet receiver is taking samples. USB changes on falls.
    always @(posedge tb.clk)
        $fdisplay(stream, "r %.0f %b%b%b%b %b%b%b", $realtime * 1000,
            tb.rst_n, tb.ena, tb.ui_in, tb.uio_in, tb.uo_out, tb.uio_out, tb.uio_oe);
    always @(negedge tb.clk)
        $fdisplay(stream, "f %.0f %b %b%b%b", $realtime * 1000, tb.uio_in,
            tb.uo_out, tb.uio_out, tb.uio_oe);
    always @(tb.ui_in, tb.rst_n)
        $fdisplay(stream, "h %.0f %b%b", $realtime * 1000, tb.rst_n, tb.ui_in);
    always @(tb.uo_out, tb.uio_out, tb.uio_oe)
        $fdisplay(stream, "o %.0f %b%b%b", $realtime * 1000, tb.uo_out, tb.uio_out, tb.uio_oe);
endmodule
