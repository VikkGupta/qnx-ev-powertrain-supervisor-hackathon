#define _POSIX_C_SOURCE 200809L
#ifdef __QNXNTO__
#define _QNX_SOURCE
#endif
#include "timing.h"
#include <arpa/inet.h>
#include <fcntl.h>
#include <inttypes.h>
#include <sched.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#define LEASE UINT64_C(100000000)
#define DRAIN_LIMIT 8
#define DEMAND 80
#define MAX_CYCLES 6000
struct row {
    unsigned slot, valid, invalid;
    uint64_t release, wake, decision, gate, receipt, ticks;
    int advice, share, front, rear, committed;
    const char *state;
};
/* Exact wire grammar: A1 followed by one space and canonical decimal 0..100. */
static int parse(const char *p, ssize_t n) {
    if (n < 4 || n > 6 || memcmp(p, "A1 ", 3)) return -1;
    if (n > 4 && p[3] == '0') return -1;
    int x = 0;
    for (ssize_t i = 3; i < n; ++i) {
        if (p[i] < '0' || p[i] > '9') return -1;
        x = x * 10 + p[i] - '0';
    }
    return x <= 100 ? x : -1;
}
static long number(const char *s, long lo, long hi) {
    char *end; errno = 0; long x = strtol(s, &end, 10);
    if (errno || !*s || *end || x < lo || x > hi) { fprintf(stderr, "invalid integer: %s\n", s); exit(1); }
    return x;
}
static void usage(void) {
    fputs("usage: supervisor LOG.csv [--cycles N] [--port N] [--bind IPv4] [--limit N] [--late-slot N] [--fifo N] [--hrt]\n", stderr);
    exit(1);
}
int main(int argc, char **argv) {
    if (argc < 2) usage();
    unsigned cycles = 1500, port = 49095, late_slot = 0;
    int limit = 100, fifo = 0, hrt = 0;
    const char *bind_ip = "127.0.0.1";
    for (int i = 2; i < argc; ++i) {
        if (!strcmp(argv[i], "--hrt")) { hrt = 1; continue; }
        if (i + 1 >= argc) usage();
        const char *key = argv[i], *v = argv[++i];
        if (!strcmp(key, "--cycles")) cycles = (unsigned)number(v, 1, MAX_CYCLES);
        else if (!strcmp(key, "--port")) port = (unsigned)number(v, 1024, 65535);
        else if (!strcmp(key, "--limit")) limit = (int)number(v, 0, 100);
        else if (!strcmp(key, "--late-slot")) late_slot = (unsigned)number(v, 1, MAX_CYCLES);
        else if (!strcmp(key, "--fifo")) fifo = (int)number(v, 1, 255);
        else if (!strcmp(key, "--bind")) bind_ip = v;
        else usage();
    }
    if (late_slot > cycles) usage();
    struct sockaddr_in addr; memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET; addr.sin_port = htons((uint16_t)port);
    if (inet_pton(AF_INET, bind_ip, &addr.sin_addr) != 1) usage();
    struct row *rows = calloc(cycles, sizeof(*rows));
    if (!rows) fail("calloc");
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) fail("socket");
    int flags = fcntl(sock, F_GETFL, 0);
    if (flags < 0 || fcntl(sock, F_SETFL, flags | O_NONBLOCK) < 0) fail("nonblocking");
    if (bind(sock, (struct sockaddr *)&addr, sizeof(addr))) fail("bind");
    if (fifo) {
        struct sched_param p = {.sched_priority = fifo};
        if (sched_setscheduler(0, SCHED_FIFO, &p)) fail("sched_setscheduler; use an authorized target configuration or omit --fifo");
    }
    struct sched_param p;
    int policy = sched_getscheduler(0);
    if (policy < 0 || sched_getparam(0, &p)) fail("scheduler readback");
    int fd = open(argv[1], O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0) fail("create new CSV (choose an unused filename)");
    FILE *log = fdopen(fd, "w");
    if (!log) fail("fdopen");
    printf("READY %s:%u cycles=%u policy=%s priority=%d uid=%lu counter_hz=%" PRIu64 "\n", bind_ip, port, cycles, policy == SCHED_FIFO ? "FIFO" : "other", p.sched_priority, (unsigned long)getuid(), counter_hz());
    fflush(stdout);
    uint64_t release = now_ns() + 10 * PERIOD, receipt = 0;
    int advice = -1, exit_code = 0;
    unsigned n = 0, committed = 0, fallback = 0, rejected = 0;
    for (unsigned slot = 1; slot <= cycles; ++slot, release += PERIOD) {
        struct row *r = &rows[n++];
        r->slot = slot; r->release = release;
        r->advice = r->share = r->front = r->rear = -1;
        wait_until(release, hrt);
        if (slot == late_slot) wait_until(release + 2 * PERIOD, hrt);
        r->wake = now_ns();
        uint64_t tick0 = counter();
        if (r->wake - release >= PERIOD) {
            r->state = "STOP_WAKE"; r->gate = r->wake; exit_code = 2; break;
        }
        /* Bounded work: a maximum of eight nonblocking receives per cycle. */
        for (unsigned i = 0; i < DRAIN_LIMIT; ++i) {
            char packet[64];
            ssize_t len = recv(sock, packet, sizeof(packet), 0);
            if (len < 0) {
                if (errno == EAGAIN || errno == EWOULDBLOCK) break;
                if (errno == EINTR) continue;
                fail("recv");
            }
            int candidate = parse(packet, len);
            if (candidate < 0) { ++r->invalid; continue; }
            advice = candidate; receipt = now_ns(); ++r->valid;
        }
        r->decision = now_ns(); r->receipt = receipt; r->advice = advice;
        int fresh = receipt && r->decision - receipt < LEASE;
        int share = fresh ? advice : 50;
        int total = DEMAND < limit ? DEMAND : limit;
        int front = total * share / 100, rear = total - front;
        r->ticks = counter() - tick0;
        r->gate = now_ns();
        rejected += r->invalid;
        if (r->gate - release >= PERIOD) { r->state = "STOP_GATE"; exit_code = 2; break; }
        /* Commit only a toy output record after the pre-commit gate. This is
           not atomic with the time check and is not an actuator safety proof. */
        r->state = fresh ? "ADVISED" : "FALLBACK";
        r->share = share; r->front = front; r->rear = rear; r->committed = 1;
        ++committed; if (!fresh) ++fallback;
    }
    fputs("slot,release_ns,wake_ns,decision_ns,gate_ns,receipt_ns,valid,invalid,advice,share,demand,limit,front,rear,committed,state,counter_ticks\n", log);
    for (unsigned i = 0; i < n; ++i) {
        const struct row *r = &rows[i];
        fprintf(log, "%u,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%u,%u,%d,%d,%d,%d,%d,%d,%d,%s,%" PRIu64 "\n", r->slot,r->release,r->wake,r->decision,r->gate,r->receipt,r->valid,r->invalid,r->advice,r->share,DEMAND,limit,r->front,r->rear,r->committed,r->state,r->ticks);
    }
    if (ferror(log) || fclose(log)) fail("write log");
    printf("rows=%u committed=%u fallback=%u invalid_packets=%u exit=%d\n", n, committed, fallback, rejected, exit_code);
    close(sock); free(rows); return exit_code;
}
