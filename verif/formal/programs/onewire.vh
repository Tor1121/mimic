    assign flags = 0;
    assign preload = 32'h33000000;
    // First master reset from idle. Arbitrary idle and reset lengths.
    reg [8:0] width = 0;
    reg [5:0] age = 0;
    always @(posedge clk) begin
        if (!run) begin
            assume(data);
        end else if (age == 0) begin
            assert(!oe);
            if (!data) begin
                if (width < 480) width <= width + 1;
            end else if (width != 0) begin
                assume(width == 480);
                age <= 1;
            end
        end else if (age <= 60) begin
            assume(data);
            age <= age + 1;
            if (age <= 15) assert(!oe);
`ifndef LIMIT_ONLY
            if (age < 37) assert(!oe);
            if (age >= 40) assert(low);
`endif
            if (age == 60) assert(low);
            cover(age == 40 && low && !$past(oe));
        end
    end

`ifdef EXAMPLE
    // Only for witnesses. Release just as the watchdog sends the machine
    // back through the reset vector for the second time.
    reg [9:0] elapsed = 0;
    always @(posedge clk) if (run && age <= 60) begin
        elapsed <= elapsed + 1;
        assume(data == (elapsed >= 519));
    end
`endif

`ifdef INDUCT
    // The first watchdog trip must have happened before release. Bound
    // the elapsed low time in the two instructions that precede it.
    always @(posedge clk) if (run && age == 0) begin
        assert(!level && div_cnt <= 1);
        assert(state[27:25] == 0 && state[20:16] == 0);
        assert(pc == ENTRY || pc == ENTRY+1 || pc == 0 || pc == 1);
        assert(wdt_cnt <= 128);
        if (pc == ENTRY) assert(width <= 3);
        if (pc == ENTRY+1) assert(width <= 2*wdt_cnt + 5);
    end

    // At two clocks per tick, the next instruction will commit at
    // age + div_cnt + 2*delay. After SET, the next issue is 60 clocks later.
    wire [16:0] due = age + div_cnt + 2*state[20:16];
    always @(posedge clk) if (run && age >= 8 && age <= 60) begin
        assert(!level && div_cnt <= 1 && state[27:25] == 0);
        if (!oe) assert(pc == 3 && due >= 36 && due <= 39);
        else assert(pc == 4 && due >= 96 && due <= 99);
    end
`endif
