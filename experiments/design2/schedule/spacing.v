`default_nettype none
// Time the payload reads of the two state machines. Clock zero for
// these bounds is the write to IRQ_FORCE. Keep the cadence checks.
module spacing(input wire clk, input wire launch, input wire [31:0] word);
    wire run, sent, header, pop;
    wire [12:0] pending;
    wire [1:0] words;
    wire [4:0] tpc;
    wire complete, driving;
    pace_check pair(.clk(clk), .launch(launch), .word(word),
        .tpc(tpc), .driving(driving), .complete(complete),
        .run(run), .sent(sent), .header(header), .pending(pending), .pop(pop), .words(words));
    wire take = run && pop && !header;
    reg [6:0] time_since = 0;
    wire [7:0] distance = {1'b0,time_since} + 1;
    always @(posedge clk) begin
        if (run) begin
            if (!sent || take || pending == 0) time_since <= 0;
            else time_since <= time_since + 1;
            // Before the first OUT, no data word has been fetched.
            // At the instruction just before driving, exactly one has.
            if (!complete && !driving) assert(words == (tpc == 4));
            else assert(words != 0);
            if (!sent) assert(words == 0 && time_since == 0 && !take);
            if (pending != 0 && sent) begin
                case (words)
                    0: begin
                        assert(distance <= 31);
                        if (take) assert(distance >= 8);
                    end
                    1: begin
                        assert(distance <= 82);
                        if (take) assert(distance == 82);
                    end
                    default: begin
                        assert(distance <= 77);
                        if (take) assert(distance >= 76);
                    end
                endcase
                if (take && words != 0) begin
`ifdef LATE
                    assert(distance > 76);
`else
                    assert(distance > 6);
`endif
                end
            end
            cover(take && !words && distance == 8);
            cover(take && !words && distance == 31);
            cover(take && words == 1 && distance == 82);
            cover(take && words > 1 && distance == 76);
            cover(take && words > 1 && distance == 77);
        end
    end
endmodule
