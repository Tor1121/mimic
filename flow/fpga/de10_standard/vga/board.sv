// Stand-in PLL, 1 MHz mode 0 header host and the board's DAC inputs.
`timescale 1ns/1ps
module board;
    bit refclk, mosi, sck;
    bit cs = 1;
    wire [35:0] gpio;
    assign gpio[2:0] = {mosi, sck, cs};
    wire [7:0] r, g, b;
    wire clk, hs, vs, blank_n, sync_n;
    wire [9:0] led;
    always #10 refclk = !refclk;

    de10_mimic dut(.CLOCK_50(refclk), .KEY(4'hf), .SW(10'b0), .LEDR(led), .GPIO(gpio),
        .VGA_CLK(clk), .VGA_HS(hs), .VGA_VS(vs), .VGA_BLANK_N(blank_n),
        .VGA_SYNC_N(sync_n), .VGA_R(r), .VGA_G(g), .VGA_B(b));

    integer trace, commands, n;
    reg [39:0] tx, answer, rx;
    initial begin
        commands = $fopen("spi.txt", "r");
        trace = $fopen("pins.bin", "wb");
        if (commands == 0 || trace == 0) $fatal(1, "file open");
        #1000;
        while ($fscanf(commands, "%d %h %h", n, tx, answer) == 3) begin
            if (n == 0) begin
                repeat (tx[31:0]) @(posedge clk);
            end else begin
                cs = 0;
                for (integer k = n-1; k >= 0; k--) begin
                    mosi = tx[k];
                    #500;
                    rx[k] = gpio[3];
                    sck = 1;
                    #500 sck = 0;
                end
                #500 cs = 1;
                #500;
                if (!tx[n-1] && rx[31:0] !== answer[31:0])
                    $fatal(1, "SPI %h read %h expected %h", tx, rx, answer);
            end
        end
        $fclose(trace);
        $finish;
    end

    // Invert the DAC wiring at its sampling edge. Check even the low bits.
    time last_edge;
    always @(posedge clk) if ($time > 900) begin
        if (last_edge != 0 && ($time-last_edge < 20 || $time-last_edge > 21))
            $fatal(1, "DAC period");
        last_edge = $time;
        if (sync_n !== 0 || r !== {4{r[7], r[6]}} ||
            g !== {4{g[7], r[6]}} || b !== {4{b[7], r[6]}})
            $fatal(1, "DAC levels");
        $fwrite(trace, "%c", {1'b0, vs, hs, blank_n, r[6], b[7], g[7], r[7]});
    end
    initial #400_000_000 $fatal(1, "timeout");
endmodule
