// SPDX-License-Identifier: Apache-2.0
// Two free-running package clocks. Each controller uses its target's clock.
// The only inter-chip connection is the resolved USB pair.
#include "Vpackage.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

using Byte = uint8_t;
using Time = int64_t;
constexpr Time HALF = 1000000;

void require(bool ok, const std::string& reason) {
    if (!ok) throw std::runtime_error(reason);
}

struct Side {
    Vpackage chip;
    const Time half;
    Time next;
    std::ofstream log;
    unsigned clocks = 0;
    bool rising = false;
    Byte mid = 0, miso = 0;

    Side(VerilatedContext& context, const char* name, Time period, Time start,
         const std::string& out)
        : chip(&context, name), half(period), next(start),
          log(out + "/" + name + ".bin", std::ios::binary) {
        require(bool(log), "Cannot write package samples");
        chip.clk = 0;
        chip.rst_n = 0;
        chip.ena = 1;
        chip.ui_in = 1;
        chip.uio_in = 8;
        chip.eval();
        for (int i = 0; i < 12; ++i) {
            chip.clk = 1; chip.eval();
            chip.clk = 0; chip.eval();
        }
        chip.rst_n = 1;
    }

    void edge(Byte value) {
        chip.uio_in = value;
        if (rising) {
            chip.eval();
            const std::array<Byte, 6> row{
                chip.ui_in, chip.uo_out, chip.uio_out, chip.uio_oe, mid, value};
            log.write(reinterpret_cast<const char*>(row.data()), row.size());
            miso = (row[1] >> 3) & 1;
            ++clocks;
        } else mid = value;
        chip.clk = rising;
        chip.eval();
        next += half;
        rising = !rising;
    }

    void close() {
        chip.final();
        log.close();
        require(bool(log), "Cannot finish package recording");
    }
};

struct Cable {
    VerilatedContext context;
    Side host, device;
    bool hide = false, dropped = false, pending = false, dropping = false;
    unsigned driven = 0;
    std::ifstream source;

    Cable(Time offset, Time phase, const std::string& out)
        : host(context, "host", HALF, 0, out),
          device(context, "device", HALF + offset, phase, out) {
        advance(host, 12);
    }

    void tick() {
        const Time t = std::min(host.next, device.next);
        const bool h_tick = host.next == t, d_tick = device.next == t;
        // Snapshot both drivers before either clock edge, including on ties.
        const Byte h = host.chip.uio_oe, d = device.chip.uio_oe;
        require((h == 0 || h == 12 || h == 48 || h == 60) && (d == 0 || d == 12)
                && !(h & d), "Incorrect direction or bus contention");
        const Byte line = ((h & 12) ? host.chip.uio_out : d ? device.chip.uio_out : 8) & 12;
        Byte seen = line;
        if (source.is_open()) {
            // Count drive time in the sender's own clocks, once per cycle.
            if (d) {
                if (d_tick && device.rising) ++driven;
            } else {
                if (hide && !dropped && driven > 300) pending = true;
                driven = 0;
            }
            if (pending && (h & 12)) {
                dropping = dropped = true;
                pending = false;
            }
            if (!(h & 12)) dropping = false;
            if (dropping) seen = 8;
            if (d_tick) {
                const int v = source.get();
                require(v == 0 || v == 64, "Missing sliced network input");
                seen |= v;
            }
        }
        if (h_tick) host.edge(line);
        if (d_tick) device.edge(seen);
    }

    void advance(Side& target, unsigned n) {
        require(n <= 3000000, "Too many clocks");
        const unsigned stop = target.clocks + n;
        while (target.clocks < stop) tick();
    }

    std::string exchange(Side& target, unsigned ticks, const std::string& tx) {
        constexpr char digits[] = "0123456789abcdef";
        require((ticks == 6 || ticks == 8) && !tx.empty() && !(tx.size() % 2)
                && tx.size() <= 8192, "SPI request");
        // The other controller may have stopped in the middle of this cycle.
        if (target.rising) advance(target, 1);
        std::string rx;
        for (char c : tx) {
            auto v = std::string(digits).find(c);
            require(v < 16, "Bad MOSI digit");
            unsigned read = 0;
            for (int i = 3; i >= 0; --i) {
                const Byte data = (v >> i & 1) << 2;
                for (unsigned j = 0; j < ticks; ++j) {
                    target.chip.ui_in = data | (j >= ticks/2 ? 2 : 0);
                    advance(target, 1);
                    if (j == ticks/2) read = (read << 1) | target.miso;
                }
            }
            rx.push_back(digits[read]);
        }
        target.chip.ui_in = 1;
        advance(target, 2*ticks);
        return rx;
    }

    void report(const std::string& result) {
        std::cout << result << " " << host.clocks << " " << device.clocks << std::endl;
    }
};

int main(int argc, char** argv) {
    if (argc != 4) return 2;
    const Time offset = std::stoll(argv[2]), phase = std::stoll(argv[3]);
    if (offset < -5000 || offset > 5000 || phase < 0 || phase >= 2*(HALF+offset)) return 2;
    Cable c(offset, phase, argv[1]);
    try {
        c.report("ready");
        unsigned n;
        char op;
        std::string word;
        while (std::cin >> op >> n) {
            std::string result = "-";
            if (op == 'i') c.advance(c.host, n);
            else if (op == 'j') c.advance(c.device, n);
            else if (op == 'f' || op == 'n') {
                require(!c.device.rising, "Incomplete receiver clock");
                c.source.open(std::string(argv[1])+"/rx.bin", std::ios::binary);
                c.hide = op == 'f';
                require(c.source.is_open() && n > 0, "Cannot open network input");
                c.advance(c.device, n);
                require(c.source.peek() == EOF, "Unused input data");
                c.source.close();
            } else {
                require((op == 'h' || op == 'd') && bool(std::cin >> word), "Unknown request");
                result = c.exchange(op == 'h' ? c.host : c.device, n, word);
            }
            c.report(result);
        }
        c.host.close();
        c.device.close();
        return std::cin.eof() ? 0 : 2;
    } catch (const std::exception& e) {
        std::cerr << e.what() << " after " << c.host.clocks << " and " << c.device.clocks << " clocks\n";
        return 1;
    }
}
