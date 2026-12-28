// Compare integer system clocks. One microsecond is mhz ticks.
#include <stdbool.h>
enum job { UART, SPI, RECORD, CAPACITY, ETH, MEMORY, PING, CAN, LS, FS };
static bool on_time(enum job j, unsigned t, unsigned mhz) {
    switch (j) {
    case MEMORY:
        return 100 * t <= 345 * mhz;
    case PING:
        return 10 * t >= 96 * mhz;
    case CAN:
        return t >= 2 * mhz && 2 * t <= 7 * mhz;
    case LS:
        return 3 * t >= 4 * mhz && 3 * t <= 13 * mhz;
    case FS:
        return 12 * t >= 2 * mhz && 24 * t <= 15 * mhz;
    default:
        return true;
    }
}
