// SPDX-License-Identifier: Apache-2.0
// Full package pins, one clock. Each command returns only sampled MISO.
// The controller cannot read D+/D-, internal buses or the other chip's state.
#include "Vpackage.h"
#include <array>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>

using Byte = uint8_t;

struct Pair {
    VerilatedContext context;
    Vpackage host{&context, "host"}, device{&context, "device"};
    std::ofstream tape;
    unsigned cycles = 0;

    void require(bool ok, const char *why) {
        if (ok) return;
        tape.flush();
        std::cerr << why << " at " << cycles << " clocks\n";
        std::exit(1);
    }

    Pair(const char *path) : tape(path, std::ios::binary) {
        require(bool(tape), "Cannot open tape");
        for (auto *p : {&host, &device}) {
            p->clk = 0;
            p->rst_n = 0;
            p->ena = 1;
            p->ui_in = 1;
            p->uio_in = 8;
            p->eval();
        }
        for (int i = 0; i < 12; ++i) {
            host.clk = device.clk = 1;
            host.eval(); device.eval();
            host.clk = device.clk = 0;
            host.eval(); device.eval();
        }
        host.rst_n = device.rst_n = 1;
        wait(12);
    }

    // All nine bytes describe package pins immediately before the rising edge.
    Byte step(bool peripheral = false, Byte spi = 1) {
        host.clk = device.clk = 0;
        host.ui_in = peripheral ? 1 : spi;
        device.ui_in = peripheral ? spi : 1;
        host.eval(); device.eval();
        const Byte h = host.uio_oe, d = device.uio_oe;
        require((h == 0 || h == 12 || h == 48 || h == 60) && (d == 0 || d == 12)
                && !(h & d), "Invalid output enables or contention");
        const Byte line = ((h & 12) ? host.uio_out : d ? device.uio_out : 8) & 12;
        host.uio_in = device.uio_in = line;
        host.eval(); device.eval();
        const std::array<Byte, 9> row{
            host.ui_in, device.ui_in, line, host.uo_out, host.uio_out, h,
            device.uo_out, device.uio_out, d};
        tape.write(reinterpret_cast<const char *>(row.data()), row.size());
        host.clk = device.clk = 1;
        host.eval(); device.eval();
        ++cycles;
        return (row[peripheral ? 6 : 3] >> 3) & 1;
    }

    void wait(unsigned count) {
        require(count < 3000000, "Wait too long");
        while (count--) step();
    }

    // After the two controllers leave, present the sliced Ethernet
    // input on both edges. The optional fault affects one receiver.
    void network(unsigned count, const std::string& prefix, bool lose) {
        require(count && count < 3000000, "Invalid trace length");
        std::ifstream source(prefix+".rx", std::ios::binary);
        std::ofstream record(prefix+".inputs", std::ios::binary);
        require(source && record, "Network input files");
        unsigned driven = 0;
        bool dropped = false, pending = false, dropping = false;
        while (count--) {
            const int mid = source.get(), rd = source.get();
            require((mid == 0 || mid == 64) && (rd == 0 || rd == 64), "Invalid receiver level");
            const Byte h = host.uio_oe, d = device.uio_oe;
            require((h == 0 || h == 12 || h == 48 || h == 60) && (d == 0 || d == 12)
                    && !(h & d), "Network phase enables");
            const Byte line = ((h & 12) ? host.uio_out : d ? device.uio_out : 8) & 12;
            // A NAK lasts less than 300 clocks. Mask the host's next
            // driven packet after the first full report, including J.
            if (d) ++driven;
            else {
                if (lose && !dropped && driven > 300) pending = true;
                driven = 0;
            }
            if (pending && (h & 12)) {
                dropping = dropped = true;
                pending = false;
            }
            if (!(h & 12)) dropping = false;
            const Byte seen = dropping ? 8 : line;
            host.ui_in = device.ui_in = 1;
            host.uio_in = line;
            device.uio_in = seen | mid;
            record.put(char(device.uio_in));
            host.clk = device.clk = 0;
            host.eval(); device.eval();
            device.uio_in = seen | rd;
            record.put(char(device.uio_in));
            host.eval(); device.eval();
            require(host.uio_oe == h && device.uio_oe == d &&
                    ((h & 12) ? host.uio_out & 12 : d ? device.uio_out & 12 : 8) == line,
                    "USB drive changed between edges");
            const std::array<Byte, 9> row{
                host.ui_in, device.ui_in, line, host.uo_out, host.uio_out, h,
                device.uo_out, device.uio_out, d};
            tape.write(reinterpret_cast<const char *>(row.data()), row.size());
            host.clk = device.clk = 1;
            host.eval(); device.eval();
            ++cycles;
        }
        record.close();
        require(source.peek() == EOF && bool(record), "Network file size or write");
    }

    std::string transfer(bool peripheral, unsigned ticks, const std::string& tx) {
        constexpr char digits[] = "0123456789abcdef";
        require((ticks == 6 || ticks == 8) && tx.size() >= 2 && tx.size()%2 == 0
                && tx.size() <= 8192, "Invalid SPI request");
        std::string rx;
        for (char c : tx) {
            auto digit = std::string(digits).find(c);
            require(digit < 16, "Bad nibble");
            unsigned nibble = 0;
            for (int bit = 3; bit >= 0; --bit) {
                const Byte data = ((digit >> bit) & 1) << 2;
                for (unsigned j = 0; j < ticks; ++j) {
                    Byte result = step(peripheral, data | ((j >= ticks/2) ? 2 : 0));
                    if (j == ticks/2) nibble = (nibble << 1) | result;
                }
            }
            rx.push_back(digits[nibble]);
        }
        wait(2*ticks);
        return rx;
    }
};

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    Pair pair(argv[1]);
    std::cout << "ready " << pair.cycles << std::endl;
    char which;
    unsigned count;
    std::string hex;
    while (std::cin >> which >> count) {
        std::string reply = "-";
        if (which == 'i') pair.wait(count);
        else if (which == 'n' || which == 'f') pair.network(count, argv[1], which == 'f');
        else {
            pair.require((which == 'h' || which == 'd') && bool(std::cin >> hex), "Invalid request");
            reply = pair.transfer(which == 'd', count, hex);
        }
        std::cout << reply << " " << pair.cycles << std::endl;
    }
    pair.host.final(); pair.device.final();
    pair.tape.close();
    return pair.tape && std::cin.eof() ? 0 : 1;
}
