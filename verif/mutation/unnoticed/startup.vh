// SPDX-License-Identifier: Apache-2.0
// Discharge the two bus-side premises of spi.sv on the connected chip.
// External pins, including SCK and CS, are unconstrained.
reg first = 1, second = 0;
initial assume (!rst_n);
always @(posedge clk) begin
    first <= !rst_ni;
    second <= rst_ni && first;
    if (rst_ni) begin
        if (first) assert (bus_addr == 0 && bus_rdata == 0);
        if (first || second) assert (hostfilt);
    end
end
