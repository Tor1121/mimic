// SPDX-License-Identifier: Apache-2.0
// One full package. The only response to the programmer is sampled MISO.
// The data source clocks four input pins after the programmer disconnects.
#include "Vpackage.h"
#include <array>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>

using Byte = uint8_t;
const std::string hex = "0123456789abcdef";

struct Board {
    VerilatedContext context;
    Vpackage chip{&context};
    std::ofstream capture;
    unsigned clocks = 0;
    bool live = false;

    void check(bool good, const char *why) {
        if (good) return;
        capture.flush();
        std::cerr << why << " at " << clocks << " clocks\n";
        std::exit(1);
    }

    explicit Board(const char *path) : capture(path, std::ios::binary) {
        check(bool(capture), "Cannot open pin capture");
        chip.clk = 0;
        chip.ena = 1;
        chip.rst_n = 0;
        chip.ui_in = 1;
        chip.uio_in = 32;
        chip.eval();
        for (int n = 0; n < 12; ++n) {
            chip.clk = 1;
            chip.eval();
            chip.clk = 0;
            chip.eval();
        }
        chip.rst_n = 1;
        idle(12);
    }

    // Hold the source throughout a clock, and sample the resolved bus
    // immediately before the rising edge. A pull-up holds the pulse wire.
    Byte cycle(Byte spi = 1, Byte source = 0) {
        chip.clk = 0;
        chip.ui_in = spi;
        const Byte oe = chip.uio_oe;
        check(!(oe & 31) && (!live || (spi == 1 && oe == 0xe0)), "Output direction or SPI");
        const Byte pins = ((source | 32) & ~oe) | (chip.uio_out & oe);
        chip.uio_in = pins;
        chip.eval();
        check(chip.uio_oe == oe && !((chip.uio_out ^ pins) & oe), "Drive changed before sample");
        const std::array<Byte, 5> row{spi, chip.uo_out, pins, chip.uio_out, oe};
        capture.write(reinterpret_cast<const char *>(row.data()), row.size());
        chip.clk = 1;
        chip.eval();
        ++clocks;
        return (row[1] >> 3) & 1;
    }

    void idle(unsigned n) {
        check(n <= 432000, "Idle count");
        while (n--) cycle();
    }

    unsigned value(char c) {
        auto digit = hex.find(c);
        check(digit < 16, "Bad digit");
        return unsigned(digit);
    }

    std::string transfer(const std::string &tx) {
        check(!live && tx.size() >= 2 && tx.size() <= 8192 && tx.size()%2 == 0, "SPI request");
        std::string rx;
        for (char c : tx) {
            unsigned digit = value(c), reply = 0;
            for (int k = 3; k >= 0; --k) {
                const Byte mosi = ((digit >> k) & 1) << 2;
                for (int j = 0; j < 8; ++j) {
                    const Byte miso = cycle(mosi | (j >= 4 ? 2 : 0));
                    if (j == 4) reply = (reply << 1) | miso;
                }
            }
            rx.push_back(hex[reply]);
        }
        idle(16);
        return rx;
    }

    void send(const std::string &body) {
        check(body.size() == 32 && (chip.uo_out & 16), "Expected READY and 16 bytes");
        live = true;
        for (char c : body) {
            Byte data = value(c);
            for (unsigned tick = 0; tick < 64; ++tick)
                cycle(1, data | ((tick >= 8 && tick < 24) ? 16 : 0));
        }
        idle(432000 - 32*64);
        check(chip.uo_out & 16, "Missing READY after frame");
    }
};

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    Board board(argv[1]);
    std::cout << "ready " << board.clocks << std::endl;
    char command;
    while (std::cin >> command) {
        std::string reply = "-";
        if (command == 'i') {
            unsigned wait;
            board.check(!board.live && bool(std::cin >> wait), "Idle after disconnect or bad count");
            board.idle(wait);
        } else {
            std::string digits;
            board.check(bool(std::cin >> digits), "Missing data");
            if (command == 's') reply = board.transfer(digits);
            else if (command == 'f') board.send(digits);
            else board.check(false, "Unknown command");
        }
        std::cout << reply << " " << board.clocks << std::endl;
    }
    board.chip.final();
    board.capture.close();
    return board.live && board.capture && std::cin.eof() ? 0 : 1;
}
