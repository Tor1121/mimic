// SPDX-License-Identifier: Apache-2.0
// Passive observations only. The launch sequence uses the original bus.
`timescale 1ns / 1ps
`default_nettype none
module scope;
    tb_core b();
    integer file, rc, we;
    reg [6:0] addr;
    reg [31:0] value;
    reg [3:0] pm, pv, dm, dv;
    integer i;
    initial begin
        repeat (3) begin #10 b.clk = 1; #10 b.clk = 0; end
        #1 b.rst_n = 1;
        #9 b.clk = 1;
        file = $fopen("start.hex", "r");
        rc = $fscanf(file, "%h %h %h\n", we, addr, value);
        while (rc == 3) begin
            #10 b.clk = 0;
            #1 b.bus_we = we[0];
            b.bus_addr = addr;
            b.bus_wdata = value;
            #9 b.clk = 1;
            rc = $fscanf(file, "%h %h %h\n", we, addr, value);
        end
        $fclose(file);
        // No bus writes or reads from this point. Take the contenders
        // immediately before the edge and the state immediately after.
        #1;
        repeat (32) begin
            #9 b.clk = 0;
            #1 b.bus_we = 0;
            b.bus_addr = 0;
            b.bus_wdata = 0;
            #8;
            for (i=0; i<4; i=i+1) begin
                pm[i] = b.dut.f_pins_mask[i*16];
                pv[i] = b.dut.f_pins_val[i*16] & pm[i];
                dm[i] = b.dut.f_dirs_mask[i*8];
                dv[i] = b.dut.f_dirs_val[i*8] & dm[i];
            end
            $write("%h %h %h %h ", pm, pv, dm, dv);
            #1 b.clk = 1;
            #1 $display("%h %h %h %h %h", b.v_pc[4:0], b.v_pc[9:5], b.v_irq,
                         b.pads_out, b.pads_oe);
        end
    end
endmodule
