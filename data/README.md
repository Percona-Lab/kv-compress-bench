# Raw results

Each directory is one study (`bench/study.py`): `results.jsonl` (one line per point: config, host/swap state, settle
history, kvbench summary), `intervals.jsonl` (per-second lines), `loads.jsonl`, `study.log`, and the plan used.

| Directory | What | Valid |
|---|---|---|
| `calib`, `pilot` | first calibration / pilot runs | indicative only |
| `valkey-swap-r1` | 40 GB, all modes, fixed 60 s warm-up | **superseded**: no settle phase (skewed disk points not steady), identical request stream in every run |
| `valkey-swap-r2` | 40 GB rerun with settle + per-run stream seed | yes |
| `valkey-swap-zstdfast-40g` | 40 GB zram zstd level 1 / -1 | yes |
| `valkey-swap-64g-r1` | 64 GB (2x RAM), all modes, kernel defaults | yes |
| `valkey-swap-64g-zswap-noshrink` | 64 GB zswap with `shrinker_enabled=N` | yes |
| `valkey-swap-varlen-r1` | values uniform 0-2000 B, 30M keys (34.6 GB) | yes |
| `valkey-swap-varlen-35m` | values uniform 0-2000 B, 35M keys (~40 GB, matches r2 memory) | yes |
| `aborted-*` | stopped runs (before the fixes) | no |

Note on `stores-r1` (2026-11-24): the 40 GB `kvrocks-lz4`, `kvrocks-zstd` and `lavik` groups overlapped builds,
smoke tests and screenshots run on the benchmark host; they are superseded by `stores-r1-rerun40`.
| `valkey-client-compress` | client-side compression (lz4, zstd -1, zstd 3), 40 GB and 64 GB, disk swap as overflow only (never used) | yes |
| `aborted-client-compress-zram` | first attempt with zram underneath (stopped) | no |

## New host (AMD EPYC 4245P, NVMe), protocol v2

| Directory | What | Valid |
|---|---|---|
| `v2-epyc4245p-calib` | thread-count calibration | yes |
| `v2-epyc4245p-20g` | 20 GB, all stores, fixed 1 KiB values | yes (no correctness point) |
| `v2-epyc4245p-38g` | middle size at 38 GB (offsets the host's 0.7 GB smaller RAM), fixed 1 KiB | yes; TidesKV round 2 lost to an OOM kill |
| `v2-epyc4245p-64g` | 64 GB, fixed 1 KiB | yes |
| `v2var-epyc4245p-sizing` | memory per key with log-normal values | yes |
| `v2var-epyc4245p-20g` | log-normal values, 20 GB | yes, except in-memory Garnet (lost 3-34% of keys, see `v2var-epyc4245p-20g-garnet-tiered`) |
| `v2var-epyc4245p-20g-garnet-tiered` | Garnet with storage tiering, log-normal 20 GB | yes |
| `v2var-epyc4245p-40g` | log-normal values, middle size (targets 38 GB despite the name) | yes |
| `v2var-epyc4245p-64g` | log-normal values, 64 GB | yes, except tiered Garnet (crashed at load: hash index full) |
| `investigate-tideskv`, `investigate-tideskv-oom` | TidesKV correctness check, stall and memory investigations | investigation data |
| `aborted-v2-epyc4245p-*` | stopped runs (6 GB RAM held by the irdma driver; 40 GB partial before the 38 GB decision) | no |

Correctness points (`checks.jsonl` in each directory) compare every GET with the last SET sent for that key.
