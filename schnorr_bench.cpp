#include <cstdio>
#include <cstring>
#include <chrono>
#include <vector>
#include <algorithm>
#include <secp256k1.h>
#include <secp256k1_schnorrsig.h>
#include <secp256k1_extrakeys.h>

static double now_us() {
    return std::chrono::duration<double, std::micro>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}

int main(int argc, char** argv) {
    int n = argc > 1 ? atoi(argv[1]) : 5000;
    secp256k1_context* ctx = secp256k1_context_create(SECP256K1_CONTEXT_SIGN | SECP256K1_CONTEXT_VERIFY);
    unsigned char seckey[32];
    for (int i = 0; i < 32; i++) seckey[i] = (unsigned char)(i * 7 + 1);
    secp256k1_keypair kp;
    if (!secp256k1_keypair_create(ctx, &kp, seckey)) return 1;
    secp256k1_xonly_pubkey pubkey;
    if (!secp256k1_keypair_xonly_pub(ctx, &pubkey, nullptr, &kp)) return 1;
    unsigned char msg[32];
    for (int i = 0; i < 32; i++) msg[i] = (unsigned char)(i * 3 + 5);
    unsigned char sig[64];
    if (!secp256k1_schnorrsig_sign32(ctx, sig, msg, &kp, nullptr)) return 1;

    // warm-up + correctness
    for (int i = 0; i < 100; i++) {
        if (!secp256k1_schnorrsig_verify(ctx, sig, msg, 32, &pubkey)) { printf("verify fail\n"); return 1; }
    }
    std::vector<double> t;
    t.reserve(n);
    for (int i = 0; i < n; i++) {
        double a = now_us();
        int ok = secp256k1_schnorrsig_verify(ctx, sig, msg, 32, &pubkey);
        double b = now_us();
        if (!ok) { printf("verify fail\n"); return 1; }
        t.push_back(b - a);
    }
    std::sort(t.begin(), t.end());
    double mean = 0; for (double x : t) mean += x; mean /= t.size();
    printf("SCHNORR_VERIFY_US mean %.4f median %.4f min %.4f max %.4f n %zu\n",
           mean, t[t.size()/2], t.front(), t.back(), t.size());
    printf("SCHNORR_SIG_BYTES 64\n");
    secp256k1_context_destroy(ctx);
    return 0;
}
