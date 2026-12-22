// SPDX-License-Identifier: Apache-2.0
// Drive the original lockstep shell and sample the contenders before each
// rising edge. No instrumented logic is inserted into any design source.
`timescale 1ns/1ps
`default_nettype none
`define TOP bench.dut
`define SM3 bench.dut.g_sm[3].u_sm
module observe;
    tb_core bench();
    integer fd, rc;
    reg [15:0] pads, mid;
    reg [3:0] flags;
    reg [6:0] addr;
    reg [31:0] data;
    wire [3:0] writers, values;
    genvar i;
    generate for (i = 0; i < 4; i = i + 1) begin : contender
        assign writers[i] = `TOP.f_pins_mask[16*i + 15];
        assign values[i] = `TOP.f_pins_val[16*i + 15] & writers[i];
    end endgenerate
    initial begin
        #1;
        $readmemh("store.hex", bench.dut.u_store.mem);
        repeat (3) begin #10 bench.clk = 1; #10 bench.clk = 0; end
        #1 bench.rst_n = 1;
        #9 bench.clk = 1;  // first clock out of reset
        fd = $fopen("pins.hex", "r");
        rc = $fscanf(fd, "%h %h %h %h %h\n", pads, mid, flags, addr, data);
        while (rc == 5) begin
            #1 if (flags[0]) bench.pads_in = mid;
            #9 bench.clk = 0;
            #1 bench.pads_in = pads;
            bench.bus_we = flags[1];
            bench.bus_re = flags[2];
            if (flags[3]) bench.bus_addr = addr;
            if (|flags[2:1]) bench.bus_wdata = data;
            #8;
            $write("%h %h %h %h %h %h %h %h %h %h ", `SM3.pc, `SM3.exec_valid,
                   `SM3.evaluate ? `SM3.instr : 16'd0, `SM3.evaluate,
                   `SM3.phase, `SM3.stall, `SM3.irq_set[4],
                   `SM3.cfg_pinctrl, `SM3.side_en, `SM3.side_pindir);
            $write("%h %h %h %h %h %h ", `SM3.ss_pins[15], `SM3.ss_dirs[15],
                   writers, values, bench.host_irq, flags[3] ? bench.bus_rdata : 32'd0);
            #1 bench.clk = 1;
            #1 $display("%h %h %h %h", `TOP.pad_out[15], `TOP.out_inv[15],
                        bench.pads_out, bench.pads_oe);
            rc = $fscanf(fd, "%h %h %h %h %h\n", pads, mid, flags, addr, data);
        end
        $fclose(fd);
    end
endmodule
`undef SM3
`undef TOP
`default_nettype wire
