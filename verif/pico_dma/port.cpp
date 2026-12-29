// Mode 0 pin driver. Each input line is a pad hold or one CS assertion.
// Capture outputs even during the SPI exchange, including inter-byte pauses.
#include "Vport.h"
#include <fstream>
#include <iostream>
#include <iomanip>
#include <string>

int main(int argc, char **argv) {
    if (argc != 2)
        return 1;
    Vport dut;
    std::ofstream trace(argv[1], std::ios::binary);
    unsigned time = 0, edges = 0;
    auto run = [&](unsigned cycles) {
        for (unsigned i = 0; i < cycles; ++i) {
            dut.clk = 0;
            dut.eval();
            dut.clk = 1;
            dut.eval();
            trace.put(dut.pins & 255);
            trace.put(dut.oe);
            ++time;
        }
    };
    dut.rst_n = dut.sck = dut.tx = dut.pads = 0;
    dut.csn = 1;
    run(8);
    dut.rst_n = 1;
    run(8);
    unsigned lanes, gap;
    std::string data;
    while (std::cin >> lanes >> gap >> data) {
        if (!lanes) {
            dut.pads = std::stoul(data);
            run(gap);
            continue;
        }
        run(10); // minimum deselect time before this command
        dut.csn = 0;
        run(4);
        std::cout << std::dec << time << ' ';
        edges = 0;
        for (size_t i = 0; i < data.size(); i += 2) {
            unsigned width = i ? lanes : 1;
            unsigned byte = std::stoul(data.substr(i, 2), nullptr, 16), rx = 0;
            if (i > 2)
                run(gap);
            for (int bit = 8 - width; bit >= 0; bit -= width) {
                dut.tx = (byte >> bit) & ((1 << width) - 1);
                run(4);
                rx = (rx << width) | (dut.rx >> (4 - width));
                dut.sck = 1;
                ++edges;
                run(4);
                dut.sck = 0;
            }
            std::cout << std::hex << std::setfill('0') << std::setw(2) << rx;
        }
        std::cout << ' ' << std::dec << edges << '\n';
        run(2);
        dut.csn = 1;
    }
    trace.close();
    return !trace.good() || !std::cin.eof();
}
