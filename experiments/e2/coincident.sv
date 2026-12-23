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
`ifdef E2_LATCH_TRACE
    defparam chip.dut.LATCH = 1;
    initial if (chip.dut.LATCH != 1 || chip.dut.u_crc.LATCH != 1 || chip.dut.u_aux_crc.LATCH != 1)
        $fatal(1, "latch mode not selected");
`endif
    wire eth = chip.dut.u_crc.en && chip.dut.u_crc.shift;
    wire usb = chip.dut.u_aux_crc.en && chip.dut.u_aux_crc.shift;
    integer n, both, first, last, count_eth, count_usb, idle, longest, fd, rc;
    integer shifts;
    reg e, u;
    reg [127:0] row;
    reg [7:0] flags;
    initial begin
        n=0; both=0; count_eth=0; count_usb=0; idle=0; longest=0;
        repeat (3) begin #5 clk=1; #5 clk=0; end
        #1 rst_n=1; #4 clk=1;
        fd = $fopen("job.hex", "r");
        if (!fd) $fatal(1, "missing trace");
        shifts = $fopen("shifts.txt", "w");
        if (!shifts) $fatal(1, "cannot record shifts");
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
            e=eth; u=usb;
            if (e || u) begin
                if (bus_we || bus_re || chip.dut.crc_route !== 4)
                    $fatal(1, "unexpected host access or owner mask at %d", n);
                if (e && {chip.dut.u_crc.owner,chip.dut.u_crc.snd,chip.dut.u_crc.setb} !== 4'b0000)
                    $fatal(1, "wrong primary owner or bank at %d", n);
                if (u && {chip.dut.u_aux_crc.owner,chip.dut.u_aux_crc.snd,chip.dut.u_aux_crc.setb} !== 4'b1001)
                    $fatal(1, "wrong auxiliary owner or bank at %d", n);
                $fwrite(shifts, "%0d %b %b %b %b %08x %08x ", n, e, u,
                        chip.dut.u_crc.data_bit, chip.dut.u_aux_crc.data_bit,
                        chip.dut.u_crc.now, chip.dut.u_aux_crc.now);
            end
            if (eth && usb) begin
                if (both==0) first=n;
                both=both+1; last=n;
                if (chip.dut.u_crc.owner !== 0 || chip.dut.u_aux_crc.owner !== 2 ||
                    chip.dut.u_crc.snd || chip.dut.u_aux_crc.snd || bus_we || bus_re)
                    $fatal(1, "wrong owners, send mode or bus traffic at %d", n);
            end
            #1 clk=1;
            #1 if ({pads_oe,pads_out} !== row[103:80]) $fatal(1, "output %d", n);
            if (e || u)
                $fdisplay(shifts, "%08x %08x %b %b", chip.dut.crc_value, chip.dut.aux_value,
                          chip.dut.crc_ok, chip.dut.aux_ok);
            n=n+1;
            rc=$fscanf(fd, "%h", row);
        end
        $fclose(shifts);
        if (!$feof(fd) || both < 20 || count_eth != 544 || count_usb != 528 || longest < 8788)
            $fatal(1, "trace incomplete %d %d %d %d", count_eth, count_usb, both, longest);
        $display("clocks %0d ethernet %0d usb %0d both %0d first %0d last %0d idle %0d",
                 n, count_eth, count_usb, both, first, last, longest);
        $finish;
    end
endmodule
