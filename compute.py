#!/usr/bin/env python3
"""Reproduce every derived number in this entry from the raw benchmark files.

Inputs are the raw measurements produced by:
  ./schnorr_bench 20000           (libsecp256k1 BIP-340 verify)
  ./sha_bench                     (OpenSSL 3.6.3 SHA-256, non-SHA-NI CPU)
  shrincs-cpp/bench_verify 500 200 (BlockstreamResearch/shrincs-cpp @7643d95, SHRINCS_B32)

Run: python3 compute.py
"""
import json, math, csv, os

# ---------------------------------------------------------------- measured
# Minima are used for capacity math (least scheduler interference); medians
# are reported for honesty. All times in microseconds.
M = {
    "schnorr": {"min_us": 35.192, "median_us": 36.344, "mean_us": 49.2115, "n": 20000, "sig_bytes": 64},
    "stateful": {"min_us": 433.463, "median_us": 548.032, "mean_us": 611.44, "n": 500,
                 "sig_bytes": 324, "sha_blocks": 2055, "hash_calls": 2046},
    "stateless": {"min_us": 1810.64, "median_us": 1874.47, "mean_us": 2076.71, "n": 200,
                  "sig_bytes": 3680, "sha_blocks": 8507, "hash_calls": 8336},
    "sha_bulk_us_per_block": 0.15951,   # 1 MiB repeated, includes full-block loop
    "sha_64B_call_us": 0.81457,        # one 64-byte SHA256() = 2 compressions incl. init/final
    "cpu": "Intel Core i5-7260U @ 2.20GHz, 4 threads, AVX2/BMI2, NO sha_ni",
    "openssl": "OpenSSL 3.6.3",
}

# ---------------------------------------------------------------- signature sizes
# SHRINCS_B32 stateful signature length from the implementation:
#   N + WOTS_SIGN_LEN + q*N + N = 16 + (32+4+16*16) + 16q + 16 = 324 + 16q
# q is the one-time state index, 0..HSF (HSF=210).
def stateful_bytes(q): return 324 + 16 * q
Q_MAX = 210

POST = {"sf_bytes": 548, "sl_bytes": 5777, "sf_vb": 298, "sl_vb": 1605, "schnorr_vb": 154}

# vB model calibrated on the post's own two points:
#   154 + (548-64)/4 + 23 = 298 ; 154 + (5777-64)/4 + 23 = 1605.25
def vb(sig_bytes):
    return 154 + (sig_bytes - 64) / 4 + 23

def cap_table():
    mixes = {
        "all_stateful_post548": vb(548),
        "all_stateless_post5777": vb(5777),
        "50_50_post": (vb(548) + vb(5777)) / 2,
        "all_stateful_draft_q0": vb(548),
        "all_stateful_draft_qavg": vb(548 + 16 * (Q_MAX // 2)),
        "all_stateful_draft_qmax": vb(548 + 16 * Q_MAX),
        "50_50_draft_qavg": (vb(548 + 16 * (Q_MAX // 2)) + vb(5777)) / 2,
        "all_stateful_B32_q0": vb(stateful_bytes(0)),
        "all_stateful_B32_qavg": vb(stateful_bytes(Q_MAX // 2)),
        "all_stateful_B32_qmax": vb(stateful_bytes(Q_MAX)),
        "all_stateless_B32_3680": vb(3680),
        "50_50_B32_qavg": (vb(stateful_bytes(Q_MAX // 2)) + vb(3680)) / 2,
        "schnorr_154": 154.0,
    }
    out = {}
    for name, v in mixes.items():
        row = {"vb": round(v, 2)}
        for W in (4_000_000, 8_000_000, 42_000_000):
            tx = int(W / (v * 4))
            row[f"tx_per_block_{W//1_000_000}M"] = tx
            verify_us = 0.0
            if "schnorr" in name:
                verify_us = M["schnorr"]["min_us"]
            elif "stateless" in name:
                verify_us = M["stateless"]["min_us"]
            else:
                verify_us = M["stateful"]["min_us"]
            row[f"val_1core_s_{W//1_000_000}M"] = round(tx * verify_us / 1e6, 3)
            row[f"val_4core_s_{W//1_000_000}M"] = round(tx * verify_us / 1e6 / 4, 3)
        out[name] = row
    return out

def node_cost(block_bytes, T):
    blocks_yr = 365.25 * 86400 / T
    growth_tb = blocks_yr * block_bytes / 1e12
    bw_mbps = block_bytes / T * 8 / 1e6
    # IBD: 2 years of full blocks; 100 Mbit/s link, 500 MB/s disk.
    data = 2 * growth_tb * 1e12
    dl_s = data / (12.5e6)
    return {"blocks_per_year": round(blocks_yr), "chain_growth_TB_per_year": round(growth_tb, 3),
            "block_relay_Mbit_per_s": round(bw_mbps, 2),
            "ibd_2yr_download_hours_100Mbit": round(dl_s / 3600, 1)}

def validation(block_bytes, T, mix):
    if mix == "stateful_post": vb_, vt = vb(548), M["stateful"]["min_us"]
    elif mix == "stateless_post": vb_, vt = vb(5777), M["stateless"]["min_us"]
    elif mix == "50_50_post": vb_, vt = (vb(548)+vb(5777))/2, (M["stateful"]["min_us"]+M["stateless"]["min_us"])/2
    elif mix == "schnorr": vb_, vt = 154.0, M["schnorr"]["min_us"]
    tx = int(block_bytes / (vb_ * 4))
    return {"tx": tx, "one_core_s": round(tx * vt / 1e6, 2), "four_core_s": round(tx * vt / 1e6 / 4, 2),
            "pct_of_interval_one_core": round(100 * (tx * vt / 1e6) / T, 2),
            "pct_of_interval_four_core": round(100 * (tx * vt / 1e6 / 4) / T, 2)}

# ---------------------------------------------------------------- stale data
def stale_stats(path="stale.csv"):
    hs = sorted(int(r["height"]) for r in csv.DictReader(open(path)))
    top = hs[-1]
    win = [h for h in hs if h >= top - 52560]
    n_win = len(win)
    rate = n_win / 52560
    d = -600 * math.log(1 - rate)
    # variability: 10k-height windows over the last 100k heights
    rates = []
    for start in range(top - 100000, top, 10000):
        c = sum(1 for h in hs if start <= h < start + 10000)
        rates.append(round(c / 10000, 5))
    return {"rows_total": len(hs), "top_height": top, "recent_52560_heights": n_win,
            "recent_stale_rate": round(rate, 5), "implied_d_seconds": round(d, 3),
            "10k_window_rates": rates}

def intervals(d):
    out = {}
    for T in (600, 300, 120, 60):
        s = 1 - math.exp(-d / T)
        blocks_yr = 365.25 * 86400 / T
        # Eyal-Sirer threshold, gamma = P(honest miner adopts attacker block in a race)
        g = 1 - math.exp(-d / T)          # propagation-based tie-break proxy
        alpha = (1 - g) / (3 - 2 * g)
        alpha_09 = (1 - 0.9) / (3 - 2 * 0.9)
        out[f"{T}s"] = {
            "stale_rate": round(s, 5),
            "stale_blocks_per_year": round(s * blocks_yr),
            "blocks_per_year": round(blocks_yr),
            "data_TB_per_year_4M_full": round(blocks_yr * 4e6 / 1e12, 3),
            "selfish_alpha_threshold_gamma_from_propagation": round(alpha, 5),
            "selfish_alpha_threshold_gamma_0.9": round(alpha_09, 5),
        }
    return out

def poisson():
    out = {}
    for T in (600, 300, 120, 60):
        row = {}
        for t in (21, 292):
            x = t / T
            row[f"t{t}_next_block"] = round(math.exp(-x) * 100, 2)
            row[f"t{t}_second_block_queue"] = round(math.exp(-x) * (1 + x) * 100, 2)
        out[f"{T}s"] = row
    return out

if __name__ == "__main__":
    res = {"measured": M, "post_sizes": POST, "capacity": cap_table()}
    res["node_cost"] = {f"{W//1_000_000}M": node_cost(W, 600) for W in (4_000_000, 8_000_000, 42_000_000)}
    res["validation_10min"] = {mix: validation(4_000_000, 600, mix) for mix in
                              ("schnorr", "stateful_post", "stateless_post", "50_50_post")}
    res["validation_42M_10min"] = {mix: validation(42_000_000, 600, mix) for mix in
                                   ("schnorr", "stateful_post", "stateless_post")}
    res["validation_4M_60s"] = {mix: validation(4_000_000, 60, mix) for mix in
                                ("stateful_post", "stateless_post", "50_50_post")}
    # per-byte verification ratios (direct, no model)
    ratio = {}
    for k in ("stateful", "stateless"):
        for sbytes, label in ((M[k]["sig_bytes"], "measured_impl"), (POST["sf_bytes" if k=="stateful" else "sl_bytes"], "post_size")):
            ratio[f"{k}_{label}"] = {
                "us_per_byte_schnorr": round(M["schnorr"]["min_us"] / 64, 5),
                "us_per_byte_shrincs": round(M[k]["min_us"] / sbytes, 5),
                "shrincs_x_cheaper_per_byte": round((M["schnorr"]["min_us"]/64) / (M[k]["min_us"]/sbytes), 3),
            }
    res["verify_per_byte"] = ratio
    res["kappa"] = {
        "bulk_compression_us": M["sha_bulk_us_per_block"],
        "kappa_bulk": round(M["schnorr"]["min_us"] / M["sha_bulk_us_per_block"], 1),
        "small_call_compression_us": M["sha_64B_call_us"] / 2,
        "kappa_small_call": round(M["schnorr"]["min_us"] / (M["sha_64B_call_us"] / 2), 1),
    }
    try:
        st = stale_stats()
        res["stale"] = st
        res["intervals"] = intervals(st["implied_d_seconds"])
    except FileNotFoundError:
        res["stale"] = "stale.csv missing"
    res["poisson"] = poisson()
    with open("results.json", "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))
