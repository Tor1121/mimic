`timescale 1ns/1ps
module annotate;
    initial begin
        $sdf_annotate("trial.sdf", tb.user_project);
        $audit();
        $display("AUDIT_DONE");
        $fflush();
    end
endmodule
