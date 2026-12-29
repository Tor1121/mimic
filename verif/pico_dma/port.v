// Same SPI and core as the chip, with independent stimulus for all 16
// inputs as in replay_top. The board's multiplexed pins are not modelled.
`default_nettype none
module port(input wire clk, rst_n, csn, sck, input wire [3:0] tx,
            output wire [3:0] rx, input wire [15:0] pads,
            output wire [15:0] pins, output wire [7:0] oe);
    wire [6:0] addr;
    wire we, re, hold, got, filt, dq_en, irq, irq_en;
    wire [31:0] wdata, rdata;
    wire [7:0] status;
    wire [11:0] width;
    wire [1:0] nib;

    mimic_spi spi (
        .clk(clk), .rst_n(rst_n), .sck(sck), .csn(csn),
        .mosi(tx[0]), .dq_in(tx[3:1]), .miso(rx[3]), .dq_out(rx[2:0]), .dq_out_en(dq_en),
        .bus_addr(addr), .bus_we(we), .bus_re(re), .rd_hold(hold), .rd_got(got),
        .bus_wdata(wdata), .bus_rdata(rdata), .fifo_status(status),
        .hostw(width), .hostnib(nib), .filter(filt)
    );
    mimic_core #(.N_SM(4), .LATCH(0)) core (
        .clk(clk), .rst_n(rst_n), .h_addr(addr), .h_we(we), .h_re(re),
        .h_hold(hold), .h_got(got), .h_wdata(wdata), .h_rdata(rdata),
        .pads_in(pads & ~{8'b0,oe}), .pads_out(pins), .pads_oe(oe),
        .host_irq(irq), .irq_pin_en(irq_en), .fifo_status(status),
        .hostw(width), .hostnib(nib), .hostfilt(filt)
    );
endmodule
`default_nettype wire
