#include <stdio.h>
#include <string.h>
#include <time.h>
#include <openssl/sha.h>

static double now_us() {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1e6 + ts.tv_nsec / 1e3;
}

int main() {
    static unsigned char buf[1 << 20];
    for (int i = 0; i < (int)sizeof(buf); i++) buf[i] = (unsigned char)(i * 31 + 7);
    unsigned char out[32];

    // bulk: 1 MiB = 16384 blocks of 64 B
    int reps = 200;
    double t0 = now_us();
    for (int i = 0; i < reps; i++) SHA256(buf, sizeof(buf), out);
    double t1 = now_us();
    double blocks = (double)reps * (sizeof(buf) / 64.0);
    printf("SHA256_BULK_US_PER_BLOCK %.5f (%.1f MiB/s, %d reps, 1 MiB each)\n",
           (t1 - t0) / blocks, (reps * 1.0) / ((t1 - t0) / 1e6), reps);

    // small: one 64-byte input (2 compressions incl. padding block)
    int n = 200000;
    t0 = now_us();
    for (int i = 0; i < n; i++) SHA256(buf, 64, out);
    t1 = now_us();
    printf("SHA256_64B_CALL_US %.5f (includes 2 compressions + init/final)\n", (t1 - t0) / n);
    printf("OPENSSL %s\n", OPENSSL_VERSION_TEXT);
    return 0;
}
