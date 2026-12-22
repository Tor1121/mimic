`timescale 1ns/1ps
`default_nettype none
module annotate;
    initial begin
        $sdf_annotate("trial.sdf", tb.user_project);
        $audit();
        $display("AUDIT_DONE");
    end
endmodule

`timescale 1ps/1ps
module tb;
    reg clk = 0, rst_n = 1, cs = 1, sck = 0, mosi = 0, line = 0;
    wire ena = 1;
    wire [7:0] ui = {5'd0, mosi, sck, cs};
    wire [7:0] pads = {1'b0, line, 6'd0};
    wire [7:0] outputs, drive, enable;
    `include "timed.vh"

    integer rises = 0, transfers = 0, poll_start = 0, frames = 0;
    integer writes = 0, reads = 0, cached = 0, samples = 0, replies = 0;
    reg response = 0, watch = 0;
    initial begin
        #100000;
        forever #10417 clk = !clk;
    end
    always @(posedge clk) rises = rises + 1;

    // The models have propagation delays even during reset. Check the
    // complete interval from one picosecond before the first rising edge.
    wire bad_pin = ^{clk, rst_n, ena, ui, pads, outputs, drive, enable} === 1'bx;
    wire bad_state = ^saved === 1'bx;
    time pin_settled = 0, state_settled = 0, reset_settled = 0;
    wire reset_ready = resets === 5534'b0;
    always @(bad_pin) if (!watch && !bad_pin) pin_settled = $time;
    always @(bad_state) if (!watch && !bad_state) state_settled = $time;
    always @(reset_ready) if (!watch && reset_ready) reset_settled = $time;
    task automatic inspect_reset;
        integer i, unknown, early;
        begin
            unknown = 0;
            early = 0;
            for (i = 0; i < 5534; i = i + 1) begin
                if (resets[i] !== 0) early = early + 1;
                if (saved[i] === 1'bx || saved[i] === 1'bz) begin
                    if (unknown < 12)
                        $display("EARLY time=%0t bit=%0d reset=%b q=%b", $time, i, resets[i], saved[i]);
                    unknown = unknown + 1;
                end
            end
            $display("PROBE time=%0t resets=%0d unknown=%0d pins=%b %b %b",
                     $time, early, unknown, outputs, drive, enable);
        end
    endtask
    integer challenge = 0, pin_errors = 0, state_errors = 0;
    always @(watch, bad_pin) if (watch && bad_pin) begin
        if (challenge != 1) $fatal(1, "unknown pin at %0t", $time);
        pin_errors = pin_errors + 1;
        $display("DETECTED pin %0t", $time);
    end
    always @(watch, bad_state) if (watch && bad_state) begin
        if (challenge != 2) $fatal(1, "unknown state at %0t", $time);
        state_errors = state_errors + 1;
        $display("DETECTED state %0t", $time);
    end
    always @(posedge sck) begin
        if (cs || bad_pin) $fatal(1, "bad SPI sample");
        samples = samples + 1;
    end

    // Use the clock that actually reaches the macro. The memory output
    // before its first read has no specified value.
    always @(posedge ram_clk) begin
        if (response) begin
            if (^ram_out === 1'bx) $fatal(1, "unknown memory reply at %0t", $time);
            replies = replies + 1;
        end
        response = 0;
        if (^{men, ren, wen} === 1'bx) $fatal(1, "unknown memory request");
        if (men) begin
            if (ren == wen || ^address === 1'bx) $fatal(1, "bad memory address");
            if (wen) begin
                if (address != writes || ^ram_in === 1'bx || (address == 33 && ram_in != 0))
                    $fatal(1, "bad write %0d at %0t", address, $time);
                writes = writes + 1;
            end else begin
                if (address >= writes || address != (reads == 0 ? cached : reads - 1))
                    $fatal(1, "read %0d with %0d words", address, writes);
                response = 1;
                reads = reads + 1;
            end
        end
    end

    task automatic spi(input integer width, input [39:0] tx, input [31:0] value, mask);
        integer i;
        reg [31:0] got;
        begin
            cs = 0;
            #100000;
            got = 0;
            for (i = width; i > 0; i = i - 1) begin
                mosi = tx[i-1];
                #100000;
                got = {got[30:0], outputs[3]};
                sck = 1;
                #100000;
                sck = 0;
            end
            #100000;
            cs = 1;
            #200000;
            transfers = transfers + 1;
            if ((got & mask) !== (value & mask))
                $fatal(1, "SPI %0d got %h expected %h mask %h", transfers, got, value, mask);
        end
    endtask

    task automatic start_packet(input integer pointer);
        begin
            cached = pointer;
            reads = 0;
            writes = 0;
        end
    endtask

    task automatic end_packet(input integer length, good);
        integer words;
        begin
            words = (length + 1) / 2;
            if (writes != 34 || reads != 2 + words || transfers - poll_start != 7 + words)
                $fatal(1, "wrong count");
            frames = frames + 1;
            $display("READOUT %0d %0d %0d %0d", length, good, reads, writes);
        end
    endtask

    initial begin
        rst_n = 0;
        #10416;
        inspect_reset();
        #100000;
        inspect_reset();
        $display("ARMED time=%0t pins=%0d state=%0d reset=%0d", $time, pin_settled,
                 state_settled, reset_settled);
        if (!reset_ready) $fatal(1, "reset has not reached every register");
        watch = 1;
        #1989584 rst_n = 1;
        repeat (10) @(posedge clk);
        #5000;
        `include "requests.vh"
        if (!watch || frames != 3 || response || replies != 104) $fatal(1, "missing response");
        $display("COMPLETE rises=%0d commands=%0d samples=%0d replies=%0d state=%0d",
                 rises, transfers, samples, replies, $bits(saved));
        // The clean measurement has ended. Make each monitor see
        // exactly one short pulse on the very next cycle.
        @(posedge clk);
        #100;
        challenge = 1;
        force outputs[3] = 1'bx;
        #100;
        release outputs[3];
        challenge = 0;
        #100;
        if (pin_errors != 1 || bad_pin || bad_state) $fatal(1, "pin detector");
        challenge = 2;
        force saved[0] = 1'bx;
        #100;
        release saved[0];
        challenge = 0;
        #100;
        if (state_errors != 1 || bad_pin || bad_state) $fatal(1, "state detector");
        $display("RECOVERED");
        $finish;
    end
endmodule
`default_nettype wire
