// SPDX-License-Identifier: Apache-2.0
// SPI only. A zero first instruction (JMP 0) keeps SM0 parked when enabled.
module host;
    reg clk = 0, rst_n = 0, cs = 1, sck = 0, mosi = 0;
    wire [7:0] out;
    always #5 clk = ~clk;
    tt_um_tor1121_mimic dut(.clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in({5'd0,mosi,sck,cs}), .uio_in(8'd0), .uo_out(out));

    task reset_chip;
        begin
            rst_n = 0; repeat (4) @(negedge clk);
            rst_n = 1; repeat (10) @(negedge clk);
        end
    endtask

    reg [31:0] reply;
    task transfer(input [7:0] cmd, input [31:0] data);
        integer i, j;
        reg [39:0] bits;
        begin
            bits = {data,cmd};
            cs = 0;
            for (i = 0; i < 40; i = i+8)
                for (j = 7; j >= 0; j = j-1) begin
                    mosi = bits[i+j]; repeat (5) @(negedge clk);
                    if (i != 0) reply[i+j-8] = out[3];
                    sck = 1; repeat (5) @(negedge clk); sck = 0;
                end
            repeat (5) @(negedge clk);
            cs = 1; repeat (8) @(negedge clk);
        end
    endtask

    task check_page(input integer other, input [31:0] pinctrl, input optional_side,
                    input [15:0] instruction, input [15:0] expected, input string label_text);
        begin
            reset_chip;
            transfer('h9b,0);
            transfer('h9c,'he021); // page zero
            transfer('h9b,32*other);
            transfer('h9c,'he022);
            transfer('ha8,1<<29); // PAGES
            if (optional_side) transfer('ha1,1<<30);
            transfer('ha5,pinctrl);
            transfer('ha4,instruction);
            repeat (120) @(negedge clk);
            transfer('h24,0);
            if (reply !== {16'd0,expected})
                $fatal(1,"%s expected %h got %h",label_text,expected,reply);
        end
    endtask

    initial begin
        reset_chip;
        // Keep a one next to the Manchester pair. A widened second
        // half clears it. Force the OUT, then enable for the next tick.
        transfer('ha5,(1<<26) | (14<<5) | (2<<20) | 12);
        transfer('ha4,'he001);
        transfer('h9a,1<<10);
        transfer('ha8,1<<14);
        transfer('ha4,'h6001);
        transfer('h80,1);
        transfer('h07,0);
        if (reply !== 'h6000) $fatal(1,"Manchester expected 6000 got %h",reply);

        // Losing a mapped high bit or gaining the adjacent unmapped
        // bit must select the wrong marker. Optional SIDE has enable=1.
        check_page(4,(3<<26)|(27<<5),0,'he004,'he022,"SET three");
        check_page(2,(1<<26)|(27<<5),0,'he002,'he021,"SET one");
        check_page(16,(5<<29)|(27<<10),0,'hf020,'he022,"SIDE five");
        check_page(8,(4<<29)|(27<<10),1,'hf020,'he021,"SIDE three");
        check_page(4,(3<<29)|(27<<10),0,'hf020,'he022,"SIDE three data");
        $display("PASS widths");
        $finish;
    end
endmodule
