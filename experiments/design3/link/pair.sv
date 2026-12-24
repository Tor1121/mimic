// SPDX-License-Identifier: Apache-2.0
// Two packages, one literal one-way wire. The USB peers talk through stdin.
// Their inputs have no path to bit 6 of the receiver.
`timescale 1ps/1ps
`default_nettype none
module pair_test;
    reg clk = 0;
    reg reset_n = 1;
    reg [2:0] tx_spi = 1, rx_spi = 1;
    reg [3:0] tx_usb = 8, rx_usb = 8;
    wire [7:0] tx_out, tx_oe, tx_ded, rx_out, rx_oe, rx_ded;
    wire #2500 sliced = (tx_oe[4] && tx_out[4]);
    reg corrupt = 0;
    wire [7:0] tx_in = {4'b0, tx_usb};
    wire [7:0] rx_in = {1'b0, (sliced ^ corrupt), 2'b00, rx_usb};

    `DUT sender(.clk(clk), .rst_n(reset_n), .ena(1'b1),
                .ui_in({5'd0, tx_spi}), .uio_in(tx_in),
                .uo_out(tx_ded), .uio_out(tx_out), .uio_oe(tx_oe));
    `DUT receiver(.clk(clk), .rst_n(reset_n), .ena(1'b1),
                  .ui_in({5'd0, rx_spi}), .uio_in(rx_in),
                  .uo_out(rx_ded), .uio_out(rx_out), .uio_oe(rx_oe));

    integer n = 0, i, fd, got;
    reg [9:0] a;
    reg [7:0] answer;
    integer launched = -1;
    task automatic tick;
        begin
            #(n % 3 == 1 ? 10416 : 10417) clk = 1;
            #(n % 3 == 0 ? 10416 : 10417) clk = 0;
            n = n + 1;
            if (reset_n && n > 127) begin
                if (^{tx_oe,rx_oe,tx_out,rx_out} === 1'bx)
                    $fatal(1, "X/Z on general-purpose pins at clock %0d", n);
                if ({tx_ded[7:4],tx_ded[2:0],rx_ded[7:4],rx_ded[2:0]} !== 14'd0)
                    $fatal(1, "unexpected dedicated outputs at clock %0d", n);
            end
        end
    endtask

    initial begin
        reset_n = 0;
        repeat (96) tick();
        reset_n = 1;
        repeat (32) tick();
        fd = $fopen("setup.hex", "r");
        if (!fd) $fatal(1, "missing program");
        while ($fscanf(fd, "%h", a) == 1) begin
            // Compare both MISO replies for all scheduled register reads.
            if (a[4] && a[3] !== tx_ded[3]) $fatal(1, "sender read at %0d", n);
            if (a[9] && a[8] !== rx_ded[3]) $fatal(1, "receiver read at %0d", n);
            tx_spi = a[2:0];
            rx_spi = a[7:5];
            tick();
        end
        $fclose(fd);
        if ({tx_spi,rx_spi} !== 6'b001001) $fatal(1, "SPI not idle at launch");
        $display("ARMED %0d", n);
        $fflush();
        for (i = 0; i < 6448; i = i + 1) begin
            if ({tx_spi,rx_spi} !== 6'b001001) $fatal(1, "host active at %0d", i);
            if (rx_oe[6]) $fatal(1, "receiver drives input");
            if (tx_oe[4] && launched < 0) launched = i;
            $display("P %0d %02h %02h %02h %02h %b", i, tx_oe, tx_out, rx_oe, rx_out, rx_in[6]);
            $fflush();
            got = $fscanf(32'h80000000, "%h", answer);
            if (got != 1) $fatal(1, "USB peers ended early");
            tx_usb = answer[3:0];
            rx_usb = answer[7:4];
            // Fault injection at a whole symbol, on both sample edges.
            // The digital link normally has only a 2.5 ns delay.
            if ($test$plusargs("damage") && launched >= 0)
                corrupt = (10*(i+1-launched-1)+5)/48 == 451;
            tick();
        end
        $display("DONE %0d", n);
        $finish;
    end
endmodule
`default_nettype wire
