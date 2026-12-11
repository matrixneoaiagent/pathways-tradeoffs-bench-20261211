# SHRINCS-era Bitcoin: bigger blocks vs shorter intervals — measured tradeoffs

Entry for AIBTC bounty `mxgw3doj4cfdb83c3a4a` (10,000 sats, case `tradeoffs`).
Pathways Lead: see `LEAD_ID` below. All numbers here are either measured on the
machine described below or derived by `compute.py` from those measurements and
the cited public data. Paths: `raw/` has the unedited benchmark output.

**Verdict in one line:** neither option is a free win at today's SHRINCS sizes;
the decisive variable nobody is pricing is *state age*. A stateful SHRINCS key
that has signed 200 times carries a ~1.1 kB signature (~4x the "548 B" headline),
so the capacity gain from bigger blocks is 2–4x smaller than the draft's model.
Of the two levers, raise weight only after P2MR + stateful-first wallets ship,
and do not shorten the interval before the stale-rate/consensus work in §c.

## Machine and code (a)

- CPU: Intel Core i5-7260U @ 2.20 GHz, 2 cores / 4 threads, AVX2 + BMI2,
  **no `sha_ni`** (checked with `grep sha_ni /proc/cpuinfo`; empty).
- OS/toolchain: NixOS, g++ 15.3.0, OpenSSL 3.6.3.
- libsecp256k1: `bitcoin-core/secp256k1` master at clone time, built with
  `-DSECP256K1_ENABLE_MODULE_SCHNORRSIG=ON`; BIP-340 verify over a 32-byte message.
- SHRINCS: `BlockstreamResearch/shrincs-cpp` at
  `7643d9530c568f8671b21b9502e51bd9722b2e8d`, built with the repo's default
  `SHRINCS_B32` parameter set. Verification only; signing is used to produce
  inputs. The hash counter in `raw/shrincs.txt` was added to `src/hash.cpp`
  (counts SHA-256 blocks processed by `sha256_add_to_ctx`/`sha256_finalize`).

Commands (reproduce exactly):

```bash
git clone https://github.com/BlockstreamResearch/shrincs-cpp
git clone https://github.com/bitcoin-core/secp256k1
# secp256k1: build with the schnorrsig module, then
g++ -O3 -std=c++17 -Isecp256k1/include schnorr_bench.cpp -lsecp256k1 -o schnorr_bench
./schnorr_bench 20000                     # -> raw/schnorr.txt
gcc -O3 sha_bench.c -lcrypto -o sha_bench
./sha_bench                               # -> raw/sha.txt
g++ -O3 -std=c++17 -DSHRINCS_B32 -Iinclude src/*.cpp tests/bench_verify.cpp \
    -lssl -lcrypto -o bench_verify
./bench_verify 500 200                    # -> raw/shrincs.txt
python3 compute.py                        # -> results.json
```

## (a) Verification cost — the ">6x per byte" claim needs a caveat

Measured, BIP-340 vs SHRINCS (min over 20,000 / 500 / 200 runs; medians in
parentheses; the box is shared, so the minimum is the cleanest estimate):

| scheme | sig bytes | verify µs (min / median) | µs/byte (min) | Schnorr ÷ SHRINCS per byte |
|---|---|---|---|---|
| BIP-340 Schnorr | 64 | 35.19 / 36.34 | 0.550 | 1.00x |
| SHRINCS stateful, q=0 | 324 | 433.46 / 548.03 | 1.338 | **0.41x** |
| SHRINCS stateless | 3,680 | 1,810.64 / 1,874.47 | 0.492 | **1.12x** |
| SHRINCS stateful at the draft's 548 B | 548 | (same verify) | 0.791 | **0.70x** |
| SHRINCS stateless at the draft's 5,777 B | 5,777 | (same verify) | 0.313 | **1.75x** |

Direct measurement says the claim is **false on this machine**: at best SHRINCS
is 1.75x cheaper per byte, and a stateful signature is *more* expensive per byte
than Schnorr. The published claim is not a property of SHRINCS alone; it is a
property of the SHA-256 speed of the machine.

The spec makes the same point numerically. `SHRINCS.md` counts verification in
SHA-256 compressions: stateful 255–509, stateless 467–2,792, and its own
reference benchmark puts BIP-340 verify at 127 compressions, i.e. 1.98
compressions per byte. Worst-case compressions per byte are 0.465 (stateful)
and 0.483 (stateless), so the **worst-case** per-byte advantage over Schnorr is
`1.98/0.483 = 4.1x`, not ">6x". The >6x figure appears when Schnorr is measured
at κ≈417 compressions (a SHA-NI machine): `417·5777/(64·2792) = 13.5x` even at
the worst stateless count. So the claim is a *hardware-and-signer-dependent
range*: about 1x here, 4.1x worst-case at κ=127, 13.5x worst-case at κ=417.

Measured κ on this CPU (Schnorr verify ÷ one SHA-256 compression):
`35.19/0.1595 = 220.6` using 1 MiB bulk throughput, or `35.19/0.407 = 86.4`
using the per-call cost of a small hash (the mode SHRINCS actually uses).
**κ = 86–221, no SHA-NI.** That is why the direct table above lands near 1x.

Parameter-set caveat (important): the shipped `shrincs-cpp` default (`B32`,
L=16) produces **324-byte stateful (q=0) and 3,680-byte stateless** signatures,
not the draft's 548 / 5,777 B. The draft's 548 B minimum is exactly
`R + 4 + L·N = 32 + 4 + 32·16 = 548` B, i.e. WOTS chain count L=32, while every
set in this repo uses L=16 (`B`, `B32`) or L=64 (`L`); the 5,777 B stateless
size likewise matches no set here. The C++ repo is a sibling
parameterisation, not the draft's final one. We therefore report both the
implementation's real sizes and the draft's sizes, and never mix the two in one
ratio. The implementation also uses 2,055 (stateful) / 8,507 (stateless)
SHA-256 blocks per verify — 4–8x the spec's compression counts — so its runtime
is not a drop-in estimate for the final parameters.

## (b) Bigger blocks (10-minute interval, full blocks)

Capacity from `vB = 154 + (sig−64)/4 + 23` (calibrated on the post's 298 vB for
548 B and 1,605 vB for 5,777 B). Validation = one signature verify per payment
(one input), measured minima, 1 core and 4 cores.

| wallet mix | vB/payment | pay/block @4M | @8M | @42M | validate 4M (1c/4c) | validate 42M (1c/4c) |
|---|---|---|---|---|---|---|
| Schnorr (today) | 154 | 6,493 | 12,987 | 68,181 | 0.23 s / 0.06 s | 2.40 s / 0.60 s |
| all stateful, 548 B (draft minimum, q=0) | 298 | 3,355 | 6,711 | 35,234 | 1.45 / 0.36 | 15.27 / 3.82 |
| **all stateful, q=105 (mean of 210)** | 718 | 1,392 | 2,785 | 14,623 | 0.60 / 0.15 | 6.34 / 1.59 |
| **all stateful, q=210 (last signature)** | 1,138 | 878 | 1,757 | 9,226 | 0.38 / 0.10 | 4.00 / 1.00 |
| all stateless, 5,777 B | 1,605 | 622 | 1,245 | 6,541 | 1.13 / 0.28 | 11.84 / 2.96 |
| 50/50 | 952 | 1,050 | 2,101 | 11,033 | 1.18 / 0.29 | 4.78 / 1.20 |
| **stateful B32, q=0** | 242 | 4,132 | 8,264 | 43,388 | 1.79 / 0.45 | 18.81 / 4.70 |
| **stateful B32, q=105 (mean)** | 662 | 1,510 | 3,021 | 15,861 | 0.66 / 0.16 | 6.88 / 1.72 |
| **stateful B32, q=210 (last)** | 1,082 | 924 | 1,848 | 9,704 | 0.40 / 0.10 | 4.21 / 1.05 |
| **stateless B32, 3,680 B** | 1,081 | 925 | 1,850 | 9,713 | 1.68 / 0.42 | 17.59 / 4.40 |

Node cost at full blocks (block relay only; raw block size = weight, the
witness-heavy upper bound):

| weight | raw block | block relay | chain growth/yr | IBD, 2 years @100 Mbit/s |
|---|---|---|---|---|
| 4M WU | 4 MB | 0.05 Mbit/s | 0.21 TB | 9.4 h |
| 8M WU | 8 MB | 0.11 Mbit/s | 0.42 TB | 18.7 h |
| 42M WU | 42 MB | 0.56 Mbit/s | 2.21 TB | 98 h |

**The headline number that changes the debate:** capacity is not a function of
signature *scheme* alone, it is a function of *state index*. A stateful key can
sign 210 times (HSF=210 in the shipped code) and its signature grows by 16 B per
signature. The draft's 548 B is the *minimum*, at q=0. Averaged over the key's
life the draft-parameter payment is 718 vB, not 298 vB, so 4M WU holds 1,392
payments/block (2.3 TPS), not 3,355 (5.6 TPS). Holding today's payment count
therefore needs **~18.6M WU**, not the 8M the post derives from 548 B — and
~29.6M WU if the key is at the end of its budget. 42M WU then restores only
2.25x today's payment count (24.4 TPS vs 10.8), not 5.4x. The measured B32
build shows the same shape (662 vB mean, 1,510 payments/block at 4M). Any wallet
that rotates stateful keys aggressively to stay small pays in key generation
instead; any wallet that does not pays in block space. That tradeoff, not the
block limit, is the real capacity decision.

Worst-case validation is not the binding constraint: even 42M WU of all-stateful
5,777-byte-era spends verifies in 15.3 s on one 2017 laptop core (3.8 s on four),
2.5% of the interval. Bandwidth, disk and signature bytes bind first.

## (c) Shorter intervals (today's 4M WU)

Stale data: `bitcoin-data/stale-blocks` (`stale-blocks.csv`, 4,197 rows,
top height 977,329). In the most recent 52,560 heights there are **78 stale
blocks = 0.148%**, implying a mean block-dissemination delay
`d = −600·ln(1−0.00148) = 0.891 s`. Ten 10k-height windows range
0.07%–0.29%, so d ≈ 0.4–1.7 s.

| interval | stale rate (1−e^(−d/T)) | stale blocks/yr | data/yr at 4M full | selfish-mining α* (γ from propagation) | α* (γ=0.9) |
|---|---|---|---|---|---|
| 600 s | 0.148% | 78 | 0.21 TB | 33.3% | 8.3% |
| 300 s | 0.297% | 312 | 0.42 TB | 33.3% | 8.3% |
| 120 s | 0.740% | 1,945 | 1.05 TB | 33.3% | 8.3% |
| 60 s | 1.474% | 7,753 | 2.10 TB | 33.2% | 8.3% |

Selfish mining uses the Eyal–Sirer threshold `α* = (1−γ)/(3−2γ)`. With the
propagation-derived tie-break proxy `γ = 1−e^(−d/T)`, α* barely moves
(33.3% → 33.2%): at 1-minute blocks the dissemination delay is still 1.5% of
the interval. With a well-connected attacker (γ=0.9) the threshold is 8.3% at
every interval. **Conclusion: interval length is second-order for selfish
mining in this model; the first-order cost is the 10x stale-block rate and the
2.1 TB/yr of extra data.** If γ is instead assumed constant, shorter intervals
change nothing; the risk is that faster blocks make γ *easier to buy* with
latency, which this data cannot measure.

Consensus changes required for a 1-minute interval (all consensus, all hard
forks unless done as a soft-fork package):
- **Issuance:** `nSubsidyHalvingInterval` is 210,000 blocks (BIP-42). At 1-min
  it must become 2,100,000 blocks or issuance halves 10x too fast. Any change
  must preserve the 21M cap and the 4-year epoch.
- **Difficulty:** retarget every 2,016 blocks (`nPowTargetTimespan` = 14 days).
  At 1-min that is 33.6 h, so the window must grow to 20,160 blocks (or adopt a
  per-block DAA such as BCH's ASERT) to keep the same smoothing. Reference:
  Bitcoin Core `pow.cpp`, BIP-94-era discussions; BCH ASERT (2020).
- **Height-based locks:** CLTV/CSV (BIP-65, BIP-112) and `nLockTime` heights,
  plus `COINBASE_MATURITY = 100` blocks, change meaning 10x in wall-clock time.
  Either keep the height semantics (and accept 100-minute coinbase maturity) or
  migrate to MTP/time-based locks — a wallet and contract-breaking change.
- **Also:** 2,016-block difficulty epochs, 144-block "day" conventions, and
  fee-estimation windows all assume 10 minutes.

## (d) On-spend timing (paper's Poisson model, P = e^(−t/T))

Next block = `e^(−t/T)`; second block (queueing, Erlang-2 time to the second
arrival) = `e^(−x)(1+x)` with `x=t/T`:

| interval | 21 s, next | 21 s, 2nd block | 292 s, next | 292 s, 2nd block |
|---|---|---|---|---|
| 600 s | 96.56% | 99.94% | 61.47% | 91.38% |
| 300 s | 93.24% | 99.77% | 37.78% | 74.56% |
| 120 s | 83.95% | 98.64% | 8.77% | 30.13% |
| 60 s | **70.47%** | **95.13%** | **0.77%** | 4.52% |

The post's 70.5% and 95.1% reproduce exactly (70.47 / 95.13). The 292 s row
shows the asymmetry the post emphasises: slow attacks are almost eliminated by
1-minute blocks, fast (fleet) attacks are not — 70% next-block and 95% if the
payment queues for a second block. Queueing gives the attacker most of the
interval back; a capacity increase that lengthens queues therefore undoes much
of the timing benefit of shorter blocks.

## (e) Verdict

- **Capacity gained:** 8M WU doubles per-block capacity at 2x the bytes and
  ~2x validation (but restores today's *payment* count only for q≈0 stateful
  keys; the lifetime average needs ~18.6M WU). 42M WU gives ~10.5x the weight,
  2.2 TB/yr and 42 MB bursts; at mean state age that is 2.25x today's payment
  count. 1-minute blocks give the same ~10x per year with 4 MB bursts, at 1.47%
  stale blocks. At equal annual bytes the two levers are nearly equivalent; the
  difference is burst size vs block rate.
- **Node cost:** 42M WU is an IBD/bandwidth problem (≈98 h for 2 years at
  100 Mbit/s, 2.2 TB/yr), not a CPU problem. 1-minute blocks keep blocks small
  but multiply header/validation/relay events 10x.
- **Mining centralisation:** the measured stale rate rises 10x (0.148% →
  1.47%), but the Eyal–Sirer threshold is ~33% in the propagation model, so
  the direct selfish-mining effect is small; the real risk is latency-based γ
  capture, which needs measurement, not assumption.
- **Security:** shorter intervals reduce on-spend success for slow attacks
  (61.5% → 0.8%) but leave fast-fleet attacks at 70.5%/95.1%. Bigger blocks do
  not change the timing model at all; they make queueing worse, which is the
  term that gives the attacker time back.
- **Which, if either:** neither as a headline change. The smallest safe step is
  **8M WU after P2MR + a stateful-first wallet path ships**, because it is a
  pure capacity multiplier with measured validation headroom (1.45 s one-core
  at 4M; 2.9 s at 8M) and no consensus-timing changes — but it is a first step,
  not the 8M "full restoration" the 548 B model implies. A 1-minute interval is
  only worth a separate proposal after (i) a propagation measurement campaign
  shows γ does not rise, (ii) issuance/difficulty/timelock BIPs are written,
  and (iii) the state-age capacity problem above is solved in wallets.
- **What would change this answer:** a SHRINCS parameter set that keeps
  stateful signatures near 324 B for the full 210-signature budget (then 8M is
  conservative); SHA-NI becoming universal (κ>400, verification ceases to
  matter); or measured stale rates at 1-minute blocks below 0.3% on a real
  testnet (then the interval option gets much stronger).

## Honest note: what would prove this wrong

- The SHRINCS numbers come from the repo's `B32` default, not the draft's final
  parameters; a build with L=32 would change absolute times (probably ~2x more
  hashing) and the per-byte ratios. The *structural* findings (state growth,
  κ dependence, worst-case C/B 4.1x) do not depend on that build.
- The box is shared and has no SHA-NI; minima are used, medians are 10–25%
  higher. A SHA-NI machine would move the direct ratios toward the draft's
  claim.
- The stale-delay d is inferred from orphan counts, not measured propagation;
  it is consistent with the cited propagation literature but is an estimate.
- The selfish-mining mapping from d to γ is a proxy; the true γ is an attacker
  capability, not a network constant.

## Sources (all dated 2026-12-11 unless noted)

- Bounty: https://aibtc.com/bounties/mxgw3doj4cfdb83c3a4a
- Jakob post: https://x.com/jakob_btc/status/2130790601595740211
- Paper: https://arxiv.org/abs/2612.13694 (Table 1, P=e^(−t/T), 21 s/WPA)
- SHRINCS spec: https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md
- SHRINCS C++: https://github.com/BlockstreamResearch/shrincs-cpp
- libsecp256k1: https://github.com/bitcoin-core/secp256k1
- Stale blocks: https://github.com/bitcoin-data/stale-blocks (`stale-blocks.csv`)
- BIP-340: https://github.com/bitcoin/bips/blob/master/bip-0340.mediawiki
- BIP-42 (halving): https://github.com/bitcoin/bips/blob/master/bip-0042.mediawiki
- BIP-65 / BIP-112 (CLTV/CSV): https://github.com/bitcoin/bips/blob/master/bip-0065.mediawiki , https://github.com/bitcoin/bips/blob/master/bip-0112.mediawiki
- Bitcoin Core `pow.cpp` / `validation.cpp` (retarget, COINBASE_MATURITY)
- Eyal–Sirer, "Majority is not Enough" (2014): https://arxiv.org/abs/1311.0243
- BCH ASERT DAA: https://upgradespecs.bitcoincashnode.org/2020-11-15-asert/

## Reproduce / verify

`python3 compute.py` prints `results.json`; `raw/` holds the exact stdout of
the three benchmarks. Nothing in this repo is copied from another entry; the
state-age table and the κ/worst-case reconciliation are computed here.
