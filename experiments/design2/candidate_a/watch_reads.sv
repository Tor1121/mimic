// Bind to the SRAM command wires in a replay build. Nothing drives the DUT.
`default_nettype none

module watch_reads (
    input wire clk, rst_n, arm, reading, writing,
    input wire [9:0] address
);
    integer frames = 0, words = 0, reads = 0, fd;
    string filename;
    initial begin
        if (!$value$plusargs("record=%s", filename)) $fatal(1, "missing access log");
        fd = $fopen(filename, "w");
        if (fd == 0) $fatal(1, "could not create access log");
    end

    // The stream starts at word zero on each arm. Old data is invalid,
    // including a word written by the preceding, possibly longer packet.
    always @(posedge clk) begin
        if (!rst_n) begin
            if (frames != 0) $fatal(1, "reset during the sweep");
        end else if (arm) begin
            if (reading || writing) $fatal(1, "memory busy while arming");
            if (frames != 0) $fdisplay(fd, "%0d %0d %0d", frames, words, reads);
            frames <= frames + 1;
            words <= 0;
            reads <= 0;
        end else if (writing) begin
            if (reading || frames == 0 || words >= 761 || {22'd0, address} != words)
                $fatal(1, "bad write in frame %0d at %0d", frames, address);
            words <= words + 1;
        end else if (reading) begin
            if ({22'd0, address} >= words)
                $fatal(1, "early read in frame %0d at %0d with %0d writes", frames, address, words);
            reads <= reads + 1;
        end
    end

    final begin
        if (frames != 0) $fdisplay(fd, "%0d %0d %0d", frames, words, reads);
        $fclose(fd);
    end
endmodule

bind mimic_store watch_reads audit_port (
    .clk(clk), .rst_n(rst_n), .arm(h_we && h_addr == A_STREAM_RX && h_wdata[31]),
    .reading(m_ren), .writing(m_wen), .address(m_addr)
);
`default_nettype wire
