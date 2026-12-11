#include <iostream>
#include <chrono>
#include <vector>
#include <algorithm>
#include <cstring>
#include "shrincs.h"

using namespace std;
using namespace SHRINCS;

int main(int argc, char** argv) {
    int n_state = argc > 1 ? atoi(argv[1]) : 300;
    int n_stateless = argc > 2 ? atoi(argv[2]) : 100;

    PublicKey pk = PublicKey();
    SecretKey sk = SecretKey();
    State state = State();
    shrincs_key_gen(pk, sk, state);

    std::vector<unsigned char> message = std::vector<unsigned char>(32, 0);

    // warm-up
    auto sig_sf = shrincs_sign_stateful(message, sk, state);
    size_t len_sf = WOTS_SIGN_LEN + state.q * N + N;
    bool ok = shrincs_verify(message, sig_sf, len_sf, pk);
    if (!ok) { cout << "stateful warmup verify FAILED" << endl; return 1; }
    delete[] sig_sf;

    std::vector<double> ts;
    ts.reserve(n_state);
    for (int i = 0; i < n_state; i++) {
        State st = state; // copy so q is stable across iterations
        auto s = shrincs_sign_stateful(message, sk, st);
        size_t len = WOTS_SIGN_LEN + st.q * N + N;
        auto t0 = std::chrono::steady_clock::now();
        bool v = shrincs_verify(message, s, len, pk);
        auto t1 = std::chrono::steady_clock::now();
        if (!v) { cout << "stateful verify FAILED at " << i << endl; return 1; }
        ts.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
        delete[] s;
    }
    // counter check on one stateful verify
    {
        State st = state;
        auto s2 = shrincs_sign_stateful(message, sk, st);
        size_t len2 = WOTS_SIGN_LEN + st.q * N + N;
        HASH::reset_counters();
        shrincs_verify(message, s2, len2, pk);
        cout << "STATEFUL_SHA256_BLOCKS " << HASH::blocks_processed()
             << " update_calls " << HASH::update_calls()
             << " final_calls " << HASH::final_calls() << "\n";
        delete[] s2;
    }
    std::sort(ts.begin(), ts.end());
    double mean = 0; for (double x : ts) mean += x; mean /= ts.size();
    cout << "STATE_SIG_LEN_BYTES " << len_sf << "\n";
    cout << "STATEFUL_VERIFY_US mean " << mean << " median " << ts[ts.size()/2]
         << " min " << ts.front() << " max " << ts.back() << " n " << ts.size() << "\n";

    auto sig_sl = shrincs_sign_stateless(message, sk);
    bool ok2 = shrincs_verify(message, sig_sl, SL_SIZE, pk);
    if (!ok2) { cout << "stateless warmup verify FAILED" << endl; return 1; }
    std::vector<double> tl;
    tl.reserve(n_stateless);
    for (int i = 0; i < n_stateless; i++) {
        auto s = shrincs_sign_stateless(message, sk);
        auto t0 = std::chrono::steady_clock::now();
        bool v = shrincs_verify(message, s, SL_SIZE, pk);
        auto t1 = std::chrono::steady_clock::now();
        if (!v) { cout << "stateless verify FAILED at " << i << endl; return 1; }
        tl.push_back(std::chrono::duration<double, std::micro>(t1 - t0).count());
        delete[] s;
    }
    {
        auto s2 = shrincs_sign_stateless(message, sk);
        HASH::reset_counters();
        shrincs_verify(message, s2, SL_SIZE, pk);
        cout << "STATELESS_SHA256_BLOCKS " << HASH::blocks_processed()
             << " update_calls " << HASH::update_calls()
             << " final_calls " << HASH::final_calls() << "\n";
        delete[] s2;
    }
    std::sort(tl.begin(), tl.end());
    double mean2 = 0; for (double x : tl) mean2 += x; mean2 /= tl.size();
    cout << "STATELESS_SIG_LEN_BYTES " << SL_SIZE << "\n";
    cout << "STATELESS_VERIFY_US mean " << mean2 << " median " << tl[tl.size()/2]
         << " min " << tl.front() << " max " << tl.back() << " n " << tl.size() << "\n";

    // signature size actually produced: signing returns allocated buffer; size constants above.
    delete[] sig_sl;
    return 0;
}
