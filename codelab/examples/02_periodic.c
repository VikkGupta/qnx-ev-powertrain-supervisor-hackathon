#define _POSIX_C_SOURCE 200809L
#ifdef __QNXNTO__
#define _QNX_SOURCE
#endif
#include "timing.h"
#include <inttypes.h>
#include <string.h>
int main(int argc, char **argv) {
    const int hrt = argc == 2 && !strcmp(argv[1], "--hrt");
    if (argc > 2 || (argc == 2 && !hrt)) { fprintf(stderr, "usage: periodic [--hrt]\n"); return 1; }
    uint64_t release = now_ns() + 10 * PERIOD, maximum = 0, max_ticks = 0;
    unsigned misses = 0;
    for (unsigned slot = 1; slot <= 100; ++slot, release += PERIOD) {
        wait_until(release, hrt);
        uint64_t c0 = counter();
        /* A toy calculation, deliberately not a physical actuator. */
        volatile unsigned output = slot * 2u;
        (void)output;
        uint64_t ticks = counter() - c0;
        uint64_t finish = now_ns(), response = finish - release;
        if (response > maximum) maximum = response;
        if (ticks > max_ticks) max_ticks = ticks;
        if (response >= PERIOD) ++misses;
    }
    printf("samples=100 period_ns=%" PRIu64 " max_response_ns=%" PRIu64 " deadline_violations=%u\n", PERIOD, maximum, misses);
    printf("max_calculation_counter_ticks=%" PRIu64 " counter_hz=%" PRIu64 "\n", max_ticks, counter_hz());
    return misses ? 2 : 0;
}
