// SPDX-License-Identifier: Apache-2.0
// Same checks on E1 and on disabled E2, using only their common signals.
`default_nettype none
module primary;
    reg clk = 0, rst_n = 0, bus_we = 0, bus_re = 0;
    reg [6:0] bus_addr = 0;
    reg [31:0] bus_wdata = 0;
    reg [15:0] pads_in = 0;
    wire [31:0] bus_rdata;
    wire [15:0] pads_out;
    wire [7:0] pads_oe;
    replay_top chip (.*);
`ifdef E2_LATCH_TRACE
    defparam chip.dut.LATCH = 1;
`endif
    integer fd, n, shifts, quiet;
    reg [127:0] r;
    initial begin
        n=0; shifts=0; quiet=0;
        repeat (3) begin #5 clk=1; #5 clk=0; end
        #1 rst_n=1; #4 clk=1;
        fd=$fopen("job.hex","r");
        if (!fd) $fatal(1, "missing primary trace");
        while ($fscanf(fd,"%h",r)==1) begin
            #2 if (r[32]) pads_in=r[31:16];
            #3 clk=0;
            #1 pads_in=r[15:0]; bus_we=r[33]; bus_re=r[34];
            if (bus_we || bus_re) begin
                bus_addr=r[46:40]; bus_wdata=bus_we ? r[79:48] : 0;
            end
            #3 if (r[35] && bus_rdata !== r[79:48]) $fatal(1, "read at %d",n);
            if (chip.dut.u_crc.en && chip.dut.u_crc.shift) begin
                if (chip.dut.u_crc.owner !== 0) $fatal(1, "owner at %d",n);
                shifts=shifts+1;
            end
`ifdef E2_CONTROL
            if (chip.dut.crc_route !== 0 || chip.dut.u_aux_crc.en !== 0)
                $fatal(1, "auxiliary active at %d",n);
`endif
            #1 clk=1;
            #1 if ({pads_oe,pads_out} !== r[103:80]) $fatal(1, "pads at %d",n);
            if (n>=541 && n<9329) begin
                if (r[39:32] !== 1 || pads_oe !== 0 || pads_out[8] !== 1)
                    $fatal(1, "access, reply or serial data at %d",n);
                quiet=quiet+1;
            end
            n=n+1;
        end
        if (!$feof(fd) || n!=9405 || shifts!=544 || quiet!=8788)
            $fatal(1, "clocks %d shifts %d quiet %d",n,shifts,quiet);
        $display("544 Ethernet shifts, no ACK, no serial data");
        $fclose(fd);
        $finish;
    end
endmodule
`default_nettype wire
