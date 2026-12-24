// SPDX-License-Identifier: Apache-2.0
// Direct bus during USB control service. From the switch through
// forwarding the core has only its ordinary filtered SPI target.
`default_nettype none
module switch_top(
    input wire clk, rst_n,
    input wire [15:0] pads_in,
    output wire [15:0] pads_out,
    output wire [7:0] pads_oe,
    input wire [6:0] direct_addr,
    input wire [31:0] direct_wdata,
    input wire direct_we, direct_re,
    output wire [31:0] rdata,
    input wire serial, sck, csn, mosi,
    output wire miso, filter_on, spi_we, spi_re,
    output wire [6:0] spi_addr,
    output wire [31:0] spi_wdata
);
    wire [7:0] fifo_status;
    wire [11:0] hostw;
    wire [1:0] hostnib;
    wire [2:0] unused_dq;
    wire dq_out_en, host_irq, irq_pin_en;

    mimic_spi #(.N_SM(4)) port (
        .clk(clk), .rst_n(rst_n), .sck(sck), .csn(csn), .mosi(mosi), .miso(miso),
        .dq_in(3'b000), .dq_out(unused_dq), .dq_out_en(dq_out_en),
        .hostnib(hostnib), .filter(filter_on), .fifo_status(fifo_status), .hostw(hostw),
        .bus_addr(spi_addr), .bus_we(spi_we), .bus_re(spi_re),
        .bus_wdata(spi_wdata), .bus_rdata(rdata)
    );
    mimic_core #(.N_SM(4), .LATCH(0)) chip (
        .clk(clk), .rst_n(rst_n), .pads_in(pads_in), .pads_out(pads_out), .pads_oe(pads_oe),
        .h_addr(serial ? spi_addr : direct_addr),
        .h_we(serial ? spi_we : direct_we), .h_re(serial ? spi_re : direct_re),
        .h_wdata(serial ? spi_wdata : direct_wdata), .h_rdata(rdata),
        .host_irq(host_irq), .irq_pin_en(irq_pin_en),
        .fifo_status(fifo_status), .hostw(hostw), .hostnib(hostnib), .hostfilt(filter_on)
    );
endmodule
`default_nettype wire
