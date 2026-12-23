// SPDX-License-Identifier: Apache-2.0
// Replay the complete recorded core bus and pad trace. Inspect both actual
// shift strobes before the active edge, independent of the model's counters.
module coincident;
    reg clk = 0, rst_n = 0, bus_we = 0, bus_re = 0;
    reg [6:0] bus_addr = 0;
    reg [31:0] bus_wdata = 0;
    reg [15:0] pads_in = 0;
    wire [31:0] bus_rdata;
    wire [15:0] pads_out;
    wire [7:0] pads_oe;
    replay_top chip (.*);
    wire eth = chip.dut.u_crc.en && chip.dut.u_crc.shift;
    wire usb = chip.dut.u_aux_crc.en && chip.dut.u_aux_crc.shift;
    integer n, both, first, last, count_eth, count_usb, idle, longest, fd, rc;
    reg [127:0] row;
    reg [7:0] flags;
    initial begin
        n=0; both=0; count_eth=0; count_usb=0; idle=0; longest=0;
        repeat (3) begin #5 clk=1; #5 clk=0; end
        #1 rst_n=1; #4 clk=1;
        fd = $fopen("job.hex", "r");
        if (!fd) $fatal(1, "missing trace");
        rc = $fscanf(fd, "%h", row);
        while (rc == 1) begin
            flags = row[39:32];
            #2 if (flags[0]) pads_in = row[31:16];
            #3 clk=0;
            #1 pads_in = row[15:0];
            bus_we=flags[1]; bus_re=flags[2];
            if (bus_we || bus_re) begin
                bus_addr=row[46:40]; bus_wdata=bus_we ? row[79:48] : 0;
                idle=0;
            end else idle=idle+1;
            if (idle>longest) longest=idle;
            #3 if (flags[3] && bus_rdata !== row[79:48]) $fatal(1, "read %d", n);
            if (eth) count_eth=count_eth+1;
            if (usb) count_usb=count_usb+1;
            if (eth && usb) begin
                if (both==0) first=n;
                both=both+1; last=n;
                if (chip.dut.u_crc.owner !== 0 || chip.dut.u_aux_crc.owner !== 2 ||
                    chip.dut.u_crc.snd || chip.dut.u_aux_crc.snd || bus_we || bus_re)
                    $fatal(1, "wrong owners, send mode or bus traffic at %d", n);
            end
            #1 clk=1;
            #1 if ({pads_oe,pads_out} !== row[103:80]) $fatal(1, "output %d", n);
            n=n+1;
            rc=$fscanf(fd, "%h", row);
        end
        if (!$feof(fd) || both < 20 || count_eth != 544 || count_usb != 528 || longest < 8788)
            $fatal(1, "trace incomplete %d %d %d %d", count_eth, count_usb, both, longest);
        $display("clocks %0d ethernet %0d usb %0d both %0d first %0d last %0d idle %0d",
                 n, count_eth, count_usb, both, first, last, longest);
        $finish;
    end
endmodule
