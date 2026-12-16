    (* anyconst *) reg [6:0] address;
    assign preload = {24'd0, address, 1'b0};
    // Enter just after START with the watcher's flag set. No repeated START.
    reg start = 1;
    assign flags = {3'd0, start, 4'd0};
    always @(posedge clk)
        if (run && clear_irq[4]) start <= 0;

    // Count actual pad edges, independently of the instruction stream.
    reg prev = 1, last_data = 0;
    reg [2:0] width = 0;
    reg [3:0] falls = 0;
    reg [7:0] byte_in = 0;
    wire trigger = falls == 8 && prev && !scl;
    reg [4:0] age = 0;
    wire ours = byte_in[7:1] == address;
    wire read = byte_in[0];
    always @(posedge clk) begin
        if (!run) begin
            assume(scl && !data);
        end else if (falls < 9) begin
            prev <= scl;
            last_data <= data;
            if (prev != scl) begin
                width <= 1;
                if (scl) begin
                    assume(width >= 6);
                    byte_in <= {byte_in[6:0], data};
                end else begin
                    assume(width >= 2);
                    falls <= falls + 1;
                end
            end else begin
                if (width < 7) width <= width + 1;
                if (scl) assume(data == last_data);
            end
            assert(!oe);
            if (trigger) age <= 1;
        end else if (age <= 21) begin
            assume(!scl);
            age <= age + 1;
            if (ours) begin
`ifndef LIMIT_ONLY
                if (age >= (read ? 12 : 15)) assert(low);
                else assert(!oe);
`endif
                if (age == 21) assert(low);
                cover(read && age == 12 && low && !$past(oe));
                cover(!read && age == 15 && low && !$past(oe));
            end
        end
    end

`ifdef EXAMPLE
    // Only for witnesses. Give counterexamples a 1 MHz bus and a clean
    // handover, even though the proof allows much shorter clock phases.
    reg [5:0] phase = 32;
    always @(posedge clk) if (run && age <= 21) begin
        phase <= phase == 47 ? 0 : phase + 1;
        assume(address == 7'h3a);
        assume(scl == (phase >= 30));
        if (falls == 0) assume(!data);
        else if (phase != 5) assume(data == $past(data));
        else if (falls == 9) assume(data);
    end
`endif

`ifdef INDUCT
    // Inductive checkpoints in long waits and once per bit, while SCL is
    // still low or just rising. All of these are obligations, never premises.
    always @(posedge clk) if (run && falls < 9) begin
        assert(age == 0 && level == 0 && y == preload && div_cnt == 0);
        assert(state[27:25] == 0 && state[20:16] == 0);
        if (width >= 4) assert(!start);
        if (falls == 0) assert(prev && byte_in == 0);
        if (falls != 0) assert((byte_in >> (falls - !prev)) == 0);
        if (prev && width >= 4 && falls == 0) assert(pc == 2);
        if (falls != 0 && ((!prev && width >= 6) || (prev && width >= 4))) begin
            assert(x == 8 - falls && osr == 0 && isr == byte_in);
            if (prev) assert(pc == 9);
            else if (width == 6 && falls == 1) assert(pc == 6);
            else assert(pc == 7);
            assert(state[13:8] == falls - (pc == 6));
        end
    end
`endif
