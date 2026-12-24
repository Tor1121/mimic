// SPDX-License-Identifier: Apache-2.0
// One frozen receiver package. All control and readback use its SPI pins.
#include "Vpackage.h"

#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>

using Byte = uint8_t;

static void check(bool pass, const char* message) {
    if (!pass) throw std::runtime_error(message);
}

struct Package {
    VerilatedContext context;
    Vpackage chip{&context, "receiver"};
    std::vector<Byte> line;
    uint64_t clocks = 0;
    size_t position = 0;
    bool playing = false;

    Package(int argc, char** argv) {
        check(argc > 1, "Missing capture");
        for (int i = 1; i < argc; ++i) {
            std::ifstream file(argv[i], std::ios::binary);
            check(bool(file), "Cannot open capture");
            line.insert(line.end(), std::istreambuf_iterator<char>(file), {});
            check(!file.bad(), "Cannot read capture");
        }
        check(!line.empty(), "Empty capture");
        chip.ena = 1;
        chip.ui_in = 1;       // SPI deselected
        chip.uio_in = 1;      // idle high on pad 0
        chip.clk = 0;
        chip.rst_n = 0;
        chip.eval();
        for (unsigned i = 0; i < 12; ++i) {
            chip.clk = 1;
            chip.eval();
            check(!chip.uio_oe, "I/O enabled during reset");
            chip.clk = 0;
            chip.eval();
        }
        chip.rst_n = 1;
        idle(12);
    }

    Byte cycle(Byte spi) {
        Byte level = 1;
        if (playing) {
            check(position < line.size(), "Past end of recording");
            level = line[position++];
            check(level <= 1, "Input must be 0 or 1");
            check(level || (spi & 1), "Pulse during SPI transfer");
        }
        chip.uio_in = level;
        chip.ui_in = spi;
        chip.eval();
        check(!chip.uio_oe, "I/O enabled before rising edge");
        const Byte miso = (chip.uo_out >> 3) & 1;
        chip.clk = 1;
        chip.eval();
        check(!chip.uio_oe, "I/O enabled after rising edge");
        chip.clk = 0;
        chip.eval();
        ++clocks;
        return miso;
    }

    void idle(uint64_t count) {
        while (count--) cycle(1);
    }

    std::string exchange(const std::string& tx) {
        const std::string digits("0123456789abcdef");
        check(!tx.empty() && tx.size() % 2 == 0, "Bad SPI transaction");
        const unsigned ticks = digits.find(tx.front()) >= 8 ? 6 : 8;
        std::string rx;
        for (char c : tx) {
            const auto digit = digits.find(c);
            check(digit < 16, "Bad MOSI");
            unsigned value = 0;
            for (int bit = 3; bit >= 0; --bit) {
                const Byte data = ((digit >> bit) & 1) << 2;
                for (unsigned j = 0; j < ticks; ++j) {
                    const Byte miso = cycle(data | (j >= ticks/2 ? 2 : 0));
                    if (j == ticks/2) value = (value << 1) | miso;
                }
            }
            rx.push_back(digits[value]);
        }
        idle(2*ticks);
        return rx;
    }

    void report(const std::string& answer) {
        std::cout << answer << " " << clocks << " " << position << std::endl;
    }

    void run() {
        report("ready");
        std::string op;
        while (std::cin >> op) {
            if (op == "play") {
                check(!playing, "Repeated playback");
                playing = true;
                report("ok");
            } else if (op == "idle") {
                uint64_t count;
                check(bool(std::cin >> count), "Missing clock count");
                idle(count);
                report("ok");
            } else if (op == "spi") {
                std::string word;
                check(bool(std::cin >> word), "Missing MOSI");
                report(exchange(word));
            } else {
                throw std::runtime_error("Unknown command");
            }
        }
        check(std::cin.eof(), "Input error");
        check(playing && position == line.size(), "Unused recording data");
        chip.final();
    }
};

int main(int argc, char** argv) {
    try {
        Package package(argc, argv);
        package.run();
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "Receiver package error: " << e.what() << "\n";
        return 1;
    }
}
