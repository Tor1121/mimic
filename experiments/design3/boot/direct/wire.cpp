// SPDX-License-Identifier: Apache-2.0
// Two independently clocked instances at the same frequency and phase.
// Only register commands are loaded. Both USB inputs come from the preceding
// outputs of these two RTL simulations, including during the control transfers.
#include "Vreplay_top.h"
#include <array>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

namespace {
constexpr unsigned START = 1206569;
constexpr unsigned END = 1255000;
constexpr unsigned HOST = 3097;
constexpr unsigned DEVICE = 652;
using Byte = uint8_t;
using Op = std::array<Byte, 6>;       // flags, address, checked read or write data
using Sample = std::array<Byte, 16>;  // standard replay format
using Report = std::array<Byte, 8>;

void need(bool pass, const char *why, unsigned cycle = 0) {
    if (!pass) {
        std::fprintf(stderr, "%s at %u\n", why, cycle);
        std::exit(1);
    }
}

uint32_t word(const Byte *p) {
    return p[0] | p[1] << 8 | p[2] << 16 | uint32_t(p[3]) << 24;
}

struct Chip {
    Vreplay_top core;
    std::vector<Sample> trace;
    Chip(VerilatedContext &ctx, const char *name) : core(&ctx, name) {
        core.clk = core.rst_n = core.bus_we = core.bus_re = 0;
        core.bus_wdata = core.bus_addr = core.pads_in = 0;
        core.eval();
        for (int i = 0; i < 3; ++i) {
            core.clk = 1; core.eval();
            core.clk = 0; core.eval();
        }
        core.rst_n = 1; core.eval();
        core.clk = 1; core.eval();
        trace.reserve(END+HOST);
    }

    void tick(Byte pins, const Op &op = {}) {
        Byte flags = op[0];
        need((flags == 0 && op == Op{}) || flags == 2 || flags == 12, "Bad bus operation");
        need(op[1] < 128, "Bad register address");
        core.clk = 0; core.eval();
        core.pads_in = pins;
        core.bus_we = flags == 2;
        core.bus_re = flags == 12;
        if (flags) {
            core.bus_addr = op[1];
            core.bus_wdata = core.bus_we ? word(&op[2]) : 0;
        }
        core.eval();
        if (core.bus_re)
            need(core.bus_rdata == word(&op[2]), "Unexpected peripheral read", trace.size());
        core.clk = 1; core.eval();
        trace.push_back({pins, 0, 0, 0, flags, op[1], op[2], op[3], op[4], op[5],
                         Byte(core.pads_out), Byte(core.pads_out >> 8), core.pads_oe});
    }

    void save(const char *path) {
        std::ofstream f(path, std::ios::binary);
        f.write(reinterpret_cast<const char *>(trace.data()), trace.size()*sizeof(Sample));
        f.close();
        need(bool(f), "Cannot write output");
        trace.clear();
    }
};

void step(Chip &host, Chip &dev, unsigned n, const Op &op) {
    const Byte h = host.core.pads_oe, d = dev.core.pads_oe;
    need((h==0 || h==12 || h==48 || h==60) && (d==0 || d==12) && !(h & d),
         "Unexpected enables or contention", n);
    // D+ is high on a released pair. Freeze this value for both rising edges.
    const Byte line = ((h & 12) ? host.core.pads_out : d ? dev.core.pads_out : 8) & 12;
    host.tick(line);
    dev.tick(line, op);
}

uint16_t crc16(const Report &r) {
    uint16_t c = 0xffff;
    for (Byte value : r) {
        c ^= value;
        for (int i = 0; i < 8; ++i)
            c = (c >> 1) ^ ((c & 1) ? 0xa001 : 0);
    }
    return c ^ 0xffff;
}

// The peripheral driver's ordinary STORE_PTR, seven STORE_DATA, IRQ_FORCE writes.
Op publish(unsigned n, const Report &data, uint16_t crc) {
    if (n == 0) return {2, 27, 0xf9, 3};  // 1017
    if (n == 4) return {2, 28, 95};
    if (n == 8) return {2, 28, 0x80, 0xc3};
    if (n >= 12 && n <= 24 && n % 4 == 0) {
        unsigned i = (n - 12) / 2;
        return {2, 28, data[i], data[i+1]};
    }
    if (n == 28) return {2, 28, Byte(crc), Byte(crc >> 8)};
    if (n == 30) return {2, 5, 32};
    return {};
}

Op read_op(std::ifstream &f) {
    Op op;
    f.read(reinterpret_cast<char *>(op.data()), op.size());
    need(bool(f), "Short command tape");
    return op;
}
}

int main() {
    VerilatedContext context;
    context.threads(1);
    Chip host(context, "host"), dev(context, "device");
    std::ifstream setup("commands.bin", std::ios::binary);
    for (unsigned n = 0; n < HOST; ++n) host.tick(8, read_op(setup));
    for (unsigned n = 0; n < DEVICE; ++n) dev.tick(8, read_op(setup));
    for (unsigned n = 0; n < START; ++n) step(host, dev, n, read_op(setup));
    need(setup.peek() == EOF && setup.eof(), "Unexpected commands after configuration");
    host.save("start.host");
    dev.save("start.device");
    std::cout << "ready " << START << std::endl;
    // Each reply is an independent experiment, starting at the same edge.
    // Only the register bus of the peripheral receives the new bytes.
    std::string mode, hex;
    unsigned delay;
    while (std::cin >> mode >> delay >> hex) {
        need(mode == "ok" || mode == "crc" || mode == "empty", "Unknown trial type");
        need(hex.size() == 16 && hex.find_first_not_of("0123456789abcdef") == std::string::npos,
             "Supply eight bytes as lower-case hex");
        need(delay <= END - START - 32, "Delay outside session");
        Report data;
        for (unsigned i = 0; i < data.size(); ++i)
            data[i] = std::strtoul(hex.substr(2*i, 2).c_str(), nullptr, 16);
        const uint16_t crc = crc16(data) ^ (mode=="crc");
        // Both models share a single-thread context. Clone it once per trial.
        host.core.prepareClone();
        pid_t child = fork();
        need(child >= 0, "Cannot clone simulation");
        host.core.atClone();
        if (child == 0) {
            for (unsigned n = START; n < END; ++n) {
                Op op = {};
                if (mode != "empty" && n >= START+delay)
                    op = publish(n - START - delay, data, crc);
                step(host, dev, n, op);
            }
            host.core.final(); dev.core.final();
            host.save("finish.host");
            dev.save("finish.device");
            std::_Exit(0);
        }
        int status;
        need(waitpid(child, &status, 0) == child && WIFEXITED(status) && !WEXITSTATUS(status),
             "Trial failed");
        std::cout << "done" << std::endl;
    }
    host.core.final(); dev.core.final();
    return 0;
}
