// Linear part of the USB receiver. The first wire level in each word
// occupies bit 31. No knowledge of the peer payload enters this table.
#include <stdint.h>

static uint32_t contribution[256][8];

static uint16_t encoded_crc(uint64_t levels) {
    unsigned previous = 1; // last symbol of DATA0 PID
    uint16_t crc = 0xffff, result = 0;
    for (int i = 63; i >= 0; --i) {
        unsigned next = (levels >> i) & 1;
        unsigned bit = next == previous;
        crc = (crc >> 1) ^ (((crc ^ bit) & 1) ? 0xa001 : 0);
        previous = next;
    }
    for (int i = 0; i < 16; ++i) {
        previous ^= (crc >> i) & 1; // complemented CRC, zero changes level
        result = (result << 1) | previous;
    }
    return result;
}

static void build_crc(void) {
    uint16_t initial = encoded_crc(0);
    for (unsigned n = 0; n < 8; ++n)
        for (unsigned v = 0; v < 256; ++v)
            contribution[v][n] = encoded_crc((uint64_t)v << (56 - 8 * n)) ^ (n ? initial : 0);
}

static inline uint32_t update(unsigned n, uint32_t bits) {
    return contribution[bits >> 24][n] ^ contribution[(bits >> 16) & 255][n + 1] ^
           contribution[(bits >> 8) & 255][n + 2] ^ contribution[bits & 255][n + 3];
}

static uint16_t can_step(unsigned index) {
    unsigned feedback = (index ^ (index >> 15)) & 1;
    return (index & 0x7ffe) ^ (feedback ? 0x4599 : 0);
}
