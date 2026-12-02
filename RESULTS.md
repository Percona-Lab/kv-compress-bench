# Results: Redis-compatible stores with data in and beyond RAM (v2)

> **AI disclosure.** This benchmark was designed, run and analyzed with an AI assistant (Claude). Results were
> spot-checked by a person, but not every number and explanation has been verified in detail, and they may contain
> mistakes. All code and raw data are in this repository; the tables below are generated from [`data/`](data/) by
> [`tools/report_v2.py`](tools/report_v2.py). Please open an issue if you find a problem.

This is the second version of the study. The first version (older host, first protocol, single-threaded Valkey only)
is archived in [reports/v1/RESULTS.md](reports/v1/RESULTS.md) and on the web at
[/v1/](https://percona-lab.github.io/kv-compress-bench/v1/). The interactive version of this report is at
**https://percona-lab.github.io/kv-compress-bench/**.

## What each server was allowed to use

Every result below was measured with these limits. **No server had the whole machine.**

| Resource | Limit |
|---|---|
| Server CPUs | 6 logical CPUs (3 cores + their hyperthreads, CPUs 1-3,7-9) for every server, pinned |
| Client CPUs | 6 logical CPUs (CPUs 0,4,5,6,10,11), shared with the OS; kvbench, 6 threads x 12 connections, one request in flight per connection (pipelined points: 8) |
| RAM | the whole host: 31.4 GB visible on the main host, 32.1 GB on the old host; no per-server memory limit |
| Disk | the host's second drive (data, swap file, tiered storage) |
| Network | loopback TCP (client and server on the same host) |

Threads per server inside its 6 CPUs:

| Server | Threads doing the work |
|---|---|
| Valkey 9.2 / Redis 8.12, "1 thread" (their default) | **1 main thread** executes commands and does all network I/O: these use about 1 of the 6 CPUs |
| Valkey 9.2 / Redis 8.12, "io-threads 6" | 1 main thread executes commands, I/O spread over 6 threads |
| KeyDB 6.3.4 | 4 server threads (`--server-threads 4`, calibrated: 6 gave the same) |
| Dragonfly 2.1 | 6 proactor threads |
| Garnet 2.2.14 | .NET thread pool |
| Kvrocks 2.17, TidesKV 0.1 | 6 workers |
| Pika 4.0.4 | 4 network threads + 6 worker threads (calibrated) |
| Lavik 0.3.2 | 6 shards pinned to the 6 CPUs |

Thread counts for the multi-threaded Valkey, Redis, KeyDB and Pika were chosen by a calibration run on each host
([bench/plans/v2/THREADS.md](bench/plans/v2/THREADS.md)).

## Hosts

| | Main host | Old host |
|---|---|---|
| Machine | Vultr bare metal `vbm-6c-32gb-amd` | Vultr bare metal `vbm-6c-32gb` |
| CPU | AMD EPYC 4245P (Zen 5), 6 cores / 12 threads, boost off (3.9 GHz) | Intel Xeon E-2286G, 6 cores / 12 threads, turbo off (4.0 GHz) |
| RAM | 32 GB installed, 31.4 GB visible (512 MiB integrated-GPU frame buffer and ~180 MiB other firmware reserved by the BIOS) | 32 GB installed, 32.1 GB visible |
| Disks | 2 x 960 GB Samsung PM9A3 NVMe | 2 x 960 GB Intel S4610 SATA SSD |
| OS | Ubuntu 26.04, kernel 7.0 | same |
| Notes | the Intel RDMA driver (`irdma`, loaded for the network card) reserved 5.6 GB of RAM and is blocked | CPU security mitigations (PTI, IBRS, MDS buffer clearing) make every system call expensive |

Because the main host has 0.7 GB less RAM, its middle data size is **38 GB** instead of 40 GB, so that both hosts
have similar headroom (see [the memory cliff](#memory-headroom-cliff)).

## Data and workloads

* Keys: integers as decimal strings. Values: **log-normal sizes** (median 700 B, mean ~960 B, 32 B to 8 KiB) and,
  as a comparison, **fixed 1 KiB**; both with 10% random characters (lz4 ~3.7x, zstd ~7.2x on 4 KiB pages).
* Data sizes as Valkey memory: **20 GB** (fits in RAM), **38 GB** (40 GB on the old host: just over RAM),
  **64 GB** (2x RAM). Key counts per size are set so that Valkey's memory matches across value-size distributions.
* 90% GET / 10% SET. Workloads: full load with uniform, zipfian 0.99, hotspot (90% of operations on 10% of keys)
  and normal (sd 5% of the key space) access; uniform with 8 requests in flight per connection ("pipelined", 20 GB
  only); and a fixed 50,000 ops/s with uniform and zipfian access (latency measured from the scheduled send time).

## Protocol (v2)

* Each store / configuration / data set is loaded once and then measured in **two rounds, each with the workloads
  in a different (seeded random) order**.
* Before every point the workload runs **at its own rate** until two 30-second chunks agree within 2% on throughput
  and within 25% (or 5 MB/s) on disk writes, so background flushing and compaction have settled (max 10 min, 30 min
  for disk-backed stores; points that never settled are counted in the data).
* Measured: 30 s warm-up + 120 s (full load) or 300 s (50k ops/s) per point and round.
* **Limitation found after publishing:** the steadiness rule (two chunks within 2%) could stop on a temporary
  plateau of a slow climb, accept a noisy server whose chunks agreed by chance, and treat a server that had died
  (0 ops/s) as steady. Results whose two rounds differ by more than 15% are marked ‡ and shown as a range; most are
  TidesKV, Pika and Lavik on the old host's SATA SSDs, and tiered Garnet (see below). The Valkey, Redis, zram, zswap
  and client-side compression results were not affected (rounds within 15%). The harness now requires three chunks
  within 2% and never accepts 0 ops/s; the published data were measured with the old rule.
* After the two rounds a **correctness point**: 2 minutes of uniform access where every GET is compared with the
  version of the last SET sent for that key (each key owned by one connection; missing keys count as failures).
  It ran for every configuration on the main host except the fixed-size 20 GB set.

### Settings that are not defaults

| Component | Setting |
|---|---|
| Valkey, Redis, KeyDB | no persistence (`--save ""`, `--appendonly no`), `--protected-mode no` (loopback only); io-threads / server-threads as above |
| Dragonfly | `--proactor_threads 6`, `--dbfilename ""` (no snapshots); tiered: `--tiered_prefix=/data/dragonfly/tier` |
| Garnet | in memory: `-m 24g` (log memory); tiered: `--storage-tier --logdir /data/garnet/log`, and `-i 1g` for 57.5M keys |
| Kvrocks | shipped `kvrocks.conf` (snappy from LSM level 2, 4 GB block cache) with `workers 6`; variant `rocksdb.compression lz4` |
| Pika | shipped `pika.conf` with `thread-num 4`, `thread-pool-size 6` |
| Lavik | `--threads 6 --pin-workers`, 300 GB data file |
| TidesKV | `workers 6`, **`sync-mode none`** (its default `interval` committed at about the disk's sync rate here, ~650 SET/s); `none` acknowledges a write before it leaves process memory |
| zram | one device, swappiness 180, `page-cluster 0`, `watermark_boost_factor 0`, `watermark_scale_factor 125`; zstd level via `algorithm_params` |
| zswap | `zsmalloc`, `max_pool_percent 50`, swap file on the data SSD, swappiness 100, same three sysctls as zram; `shrinker_enabled` kernel default `Y` unless marked "shrinker off" |
| disk swap | swap file on the data SSD, swappiness 60 |
| client-side compression | kvbench `--client-compress lz4` / `zstd:3`: each value compressed before SET, decompressed after GET; disk swap as overflow (never used) |
| Host | `vm.overcommit_memory=1`, performance governor, turbo/boost off, conntrack skipped for loopback, `irdma` blocked |

## Summary

Main host (AMD EPYC 4245P, NVMe), log-normal value sizes unless noted. Throughput at full load, uniform access,
mean of two rounds. All servers ran on the same 6 logical CPUs (see the limits above).

* **Data beyond RAM: compressing values in the client beats every server-side option.** With lz4 or zstd applied by
  the client before SET, 38 GB and 64 GB of values fit in RAM: single-threaded Valkey does 273-280k ops/s with
  p99.9 of 46-48 µs at 50k ops/s, the same as with the data uncompressed in RAM (265k). The cost moves to the
  client (+1 to +5 µs of CPU per operation). Values become opaque to the server (no APPEND, GETRANGE, INCR on them).
* **Without changing the client, the fastest options beyond RAM are Valkey with io-threads plus zram (lz4), and
  Dragonfly with SSD tiering.** At 38 GB: Valkey io-threads + zram 524k uniform and 0.96-1.10M with a hot set;
  tiered Dragonfly 654k uniform and 0.76-0.81M with a hot set. At 64 GB (2x RAM): Valkey io-threads + zram 241k
  uniform and 0.48-0.62M with a hot set, tiered Dragonfly 511k and 0.74-0.76M. Their p99.9 at 50k ops/s is
  0.2-3 ms. Garnet with SSD tiering keeps all data, but its throughput was not stable: the two rounds differed by
  up to 5.5x, depending on how long the workload had run and what ran before (see the notes); it was not rerun.
* **Single-threaded Valkey with zram lz4, or with zswap with the shrinker off, loses 19% of its in-RAM throughput at
  38 GB and 41% at 64 GB** with uniform access (216k and 156k vs 265k), much less with a hot set, with p99.9 of
  0.1-0.7 ms at 50k ops/s. zram and zswap (shrinker off) are equivalent; zstd -1 is slower than lz4. Disk swap is
  3-8x slower than zram with uniform access and cannot hold 50k ops/s at 64 GB.
* **With data in RAM (20 GB) the multi-threaded servers are close at one request per connection:** Valkey
  io-threads 1.10M, Redis io-threads 1.03M, Dragonfly 0.91M, KeyDB 0.65M ops/s. Single-threaded Valkey and Redis
  do 265-268k with the least CPU per operation (3.7-3.8 µs). With 8 requests in flight per connection, Redis
  io-threads (1.92M) and Dragonfly (2.00M) lead; Garnet led with fixed-size values (4.30M) but its in-memory mode
  lost keys with variable sizes (see the notes).
* **Stores that keep data on SSD:** Lavik reads every GET from NVMe and does 354-403k ops/s regardless of data size,
  with p99.9 of 0.25-0.37 ms at 50k ops/s. Kvrocks with lz4 does 254-301k, 41-47% more than its shipped
  configuration (snappy). Pika and TidesKV are fast with a hot set but stall for seconds under load.
* **Correctness:** every configuration checked on the main host passed (every GET equal to the last SET sent),
  except Garnet's in-memory mode with variable-size values, which silently dropped keys. TidesKV's fixed-size 38 GB
  check could not run because the server had been OOM-killed; it also failed during the fixed-size 20 GB run.
* **Value sizes matter:** the variable-size runs exposed Garnet's data loss and changed memory per key and
  compression: client-side zstd shrank the bytes sent by 4.9x (fixed 1 KiB: 4.2x), but because the same data size
  needs more keys, Valkey's memory shrank 4.2x (fixed: 4.4x). Fixed-size results are kept as a comparison.
* **Hardware:** the EPYC host is 1.8-2.7x faster than the 2019 Xeon for most configurations, mostly because system
  calls are much cheaper without the Xeon's security mitigations. Where the disk does the work, NVMe vs SATA adds
  more: Lavik 5.2-5.7x, tiered Dragonfly 3.8-5.2x, Valkey with disk swap 3.9-4.0x. TidesKV, limited by its stalls,
  gained only 1.3-1.5x at 38/40 and 64 GB.

## Tables

### Log-normal value sizes (median 700 B, mean ~960 B, 32 B - 8 KiB)

#### 20 GB of data (fits in RAM), new host

Throughput in ops/s at full load (mean of two rounds); † = the client used >90% of its CPUs, so the number is a lower bound; ‡ = the two rounds differ by more than 15%, shown as the range of the two rounds instead of the mean; ¹ = only one round completed (the server failed in the other). Stall s = measured seconds (all workloads, both rounds) in which a request waited >100 ms. Check = correctness point: every GET compared with the last SET sent for that key.

| Configuration | Threads | Uniform | Zipfian | Pipelined (8) | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Server CPU µs/op | Stall s | Check |
|---|---|---|---|---|---|---|---|---|
| Valkey 9.2, 1 thread | 1 main thread | 265k | 282k | 1.02M | 31 µs, 52 µs / 31 µs, 51 µs | 3.8 | 0 | pass |
| Valkey 9.2, io-threads 6 | main + 5 I/O threads | 1.10M | 1.17M | 1.51M | 32 µs, 91 µs / 31 µs, 76 µs | 5.4 | 0 | pass |
| Redis 8.12, 1 thread | 1 main thread | 268k | 286k | 1.04M | 31 µs, 45 µs / 31 µs, 46 µs | 3.7 | 0 | pass |
| Redis 8.12, io-threads 6 | main + 5 I/O threads | 1.03M | 1.06M | 1.92M | 29 µs, 65 µs / 29 µs, 63 µs | 4.8 | 0 | pass |
| KeyDB 6.3.4 | 4 server threads | 649k | 759k | 784k | 34 µs, 64 µs / 33 µs, 75 µs | 6.2 | 0 | pass |
| Dragonfly 2.1 | 6 proactor threads | 914k | 946k | 2.00M | 26 µs, 30 µs / 26 µs, 91 µs | 6.5 | 0 | pass |
| Garnet 2.2.14 (in memory) | .NET thread pool | invalid | invalid | invalid | invalid | 5.5 | 0 | FAIL (59,021,690 of 116,563,422) |
| Garnet 2.2.14, tiered to SSD | .NET thread pool | 374k | 596k-735k ‡ | 350k-416k ‡ | 242 µs, 354 µs / 247 µs, 361 µs | 16.0 | 0 | pass |
| Kvrocks 2.17, lz4 | 6 workers | 290k | 454k | 360k | 54 µs, 70 µs / 72 µs, 97 µs | 20.5 | 0 | pass |
| Kvrocks 2.17 (shipped config) | 6 workers | 205k | 386k | 241k | 83 µs, 220 µs / 93 µs, 163 µs | 29.1 | 0 | pass |
| Pika 4.0.4 | 4 network + 6 worker threads | 327k | 516k | 424k | 48 µs, 68 µs / 55 µs, 130 µs | 17.4 | 4 | pass |
| Lavik 0.3.2 | 6 shards | 384k | 464k | 391k | 159 µs, 279 µs / 163 µs, 298 µs | 15.0 | 0 | pass |
| TidesKV 0.1, sync none | 6 workers | 448k | 590k | 578k | 38 µs, 189.3 ms / 34 µs, 112.7 ms | 12.9 | 42 | pass |

#### 38 GB of data, new host (31.4 GB RAM)

| Configuration | Uniform | Zipfian | Hotspot | Normal | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Stall s | Check |
|---|---|---|---|---|---|---|---|
| Valkey + client-side lz4 | 276k | 290k | 281k | 280k | 30 µs, 47 µs / 31 µs, 48 µs | 0 | pass |
| Valkey + client-side zstd 3 | 280k | 297k | 288k | 285k | 30 µs, 46 µs / 30 µs, 46 µs | 0 | pass |
| Valkey io-threads 6 + zram lz4 | 524k | 964k | 956k | 1.10M | 45 µs, 1.2 ms / 46 µs, 227 µs | 0 | pass |
| Valkey + zram lz4 | 216k | 266k | 258k | 265k | 42 µs, 132 µs / 44 µs, 222 µs | 0 | pass |
| Valkey + zswap lz4, shrinker off | 214k | 264k | 259k | 265k | 43 µs, 124 µs / 43 µs, 132 µs | 0 | pass |
| Valkey + disk swap | 72k | 194k | 203k | 259k | 129.4 ms, 206.7 ms / 866 µs, 3.0 ms | 75 | pass |
| Dragonfly 2.1, tiered to SSD | 654k | 796k | 763k | 805k | 172 µs, 404 µs / 272 µs, 2.9 ms | 0 | pass |
| Garnet 2.2.14, tiered to SSD | 189k | 686k | 761k | 201k-694k ‡ | 316 µs, 2.5 ms / 318 µs, 1.5 ms | 0 | pass |
| Kvrocks 2.17, lz4 | 270k | 426k | 308k | 327k | 63 µs, 124 µs / 65 µs, 84 µs | 0 | pass |
| Pika 4.0.4 | 197k | 416k | 426k | 491k | 183 µs, 2.1 ms / 161 µs, 1.8 ms | 53 | pass |
| Lavik 0.3.2 | 311k-398k ‡ | 469k | 385k | 383k | 157 µs, 257 µs / 159 µs, 287 µs | 0 | pass |
| TidesKV 0.1, sync none | 274k-409k ‡ | 462k-559k ‡ | 323k-492k ‡ | 532k | 35 µs, 43 µs / 224 µs, 770.7 ms | 33 | pass |

#### 64 GB of data, new host (31.4 GB RAM)

| Configuration | Uniform | Zipfian | Hotspot | Normal | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Stall s | Check |
|---|---|---|---|---|---|---|---|
| Valkey + client-side lz4 | 273k | 288k | 281k | 278k | 31 µs, 48 µs / 30 µs, 47 µs | 0 | pass |
| Valkey + client-side zstd 3 | 275k | 292k | 284k | 282k | 30 µs, 46 µs / 31 µs, 46 µs | 0 | pass |
| Valkey io-threads 6 + zram lz4 | 241k | 619k | 481k | 509k-632k ‡ | 125 µs, 2.9 ms / 120 µs, 2.8 ms | 0 | pass |
| Valkey + zram lz4 | 156k | 234k | 234k | 231k | 64 µs, 285 µs / 66 µs, 337 µs | 0 | pass |
| Valkey + zswap lz4, shrinker off | 151k | 229k | 233k | 223k | 64 µs, 223 µs / 66 µs, 684 µs | 0 | pass |
| Valkey + disk swap | 26k | 93k | 125k | 243k | missed | 600 | pass |
| Dragonfly 2.1, tiered to SSD | 511k | 757k | 758k | 735k | 248 µs, 502 µs / 222 µs, 379 µs | 0 | pass |
| Garnet 2.2.14, tiered to SSD | 112k-180k ‡ | 402k-672k ‡ | 680k | 532k | 339 µs, 2.7 ms / 336 µs, 2.6 ms | 0 | pass |
| Kvrocks 2.17, lz4 | 254k | 398k | 271k | 297k | 60 µs, 118 µs / 68 µs, 156 µs | 0 | pass |
| Pika 4.0.4 | 129k | 379k | 423k | 370k | 424 µs, 1.2 ms / 191 µs, 486 µs | 1 | pass |
| Lavik 0.3.2 | 399k | 471k | 388k | 393k | 156 µs, 256 µs / 158 µs, 274 µs | 0 | pass |
| TidesKV 0.1, sync none | 139k-319k ‡ | 501k-586k ‡ | 423k | 491k | 109 µs, 597.2 ms / 120 µs, 51.6 ms | 37 | pass |

### Fixed 1 KiB values

#### 20 GB of data (fits in RAM), new host

| Configuration | Threads | Uniform | Zipfian | Pipelined (8) | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Server CPU µs/op | Stall s | Check |
|---|---|---|---|---|---|---|---|---|
| Valkey 9.2, 1 thread | 1 main thread | 269k | 287k | 1.04M | 30 µs, 48 µs / 30 µs, 44 µs | 3.7 | 0 | - |
| Valkey 9.2, io-threads 6 | main + 5 I/O threads | 1.12M | 1.20M | 1.55M | 30 µs, 75 µs / 30 µs, 91 µs | 5.3 | 0 | - |
| Redis 8.12, 1 thread | 1 main thread | 273k | 294k | 1.01M | 31 µs, 45 µs / 31 µs, 46 µs | 3.7 | 0 | - |
| Redis 8.12, io-threads 6 | main + 5 I/O threads | 1.04M | 1.06M | 1.97M | 29 µs, 64 µs / 28 µs, 62 µs | 4.8 | 0 | - |
| KeyDB 6.3.4 | 4 server threads | 647k | 774k | 787k | 33 µs, 85 µs / 32 µs, 83 µs | 6.2 | 0 | - |
| Dragonfly 2.1 | 6 proactor threads | 924k | 964k | 2.11M | 26 µs, 187 µs / 26 µs, 212 µs | 6.5 | 0 | - |
| Garnet 2.2.14 (in memory) | .NET thread pool | 1.08M | 1.11M | 4.30M | 23 µs, 26 µs / 23 µs, 25 µs | 5.5 | 0 | - |
| Kvrocks 2.17, lz4 | 6 workers | 301k | 471k | 379k | 58 µs, 73 µs / 64 µs, 81 µs | 19.8 | 0 | - |
| Kvrocks 2.17 (shipped config) | 6 workers | 212k | 399k | 248k | 78 µs, 101 µs / 87 µs, 122 µs | 28.1 | 0 | - |
| Pika 4.0.4 | 4 network + 6 worker threads | 277k-379k ‡ | 528k | 311k-534k ‡ | 116 µs, 172 µs / 46 µs, 57 µs | 16.2 | 0 | - |
| Lavik 0.3.2 | 6 shards | 383k | 472k | 384k | 156 µs, 260 µs / 156 µs, 246 µs | 15.0 | 0 | - |
| TidesKV 0.1, sync none | 6 workers | 420k ¹ | 575k ¹ | 536k ¹ | 543.7 ms, 1.9 s ¹ | 11.5 | 41 | - |

#### 38 GB of data, new host

| Configuration | Uniform | Zipfian | Hotspot | Normal | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Stall s | Check |
|---|---|---|---|---|---|---|---|
| Valkey + client-side lz4 | 279k | 294k | 285k | 283k | 30 µs, 46 µs / 30 µs, 46 µs | 0 | pass |
| Valkey + client-side zstd 3 | 280k | 297k | 285k | 286k | 30 µs, 46 µs / 30 µs, 50 µs | 0 | pass |
| Valkey io-threads 6 + zram lz4 | 427k | 922k | 928k | 1.11M | 46 µs, 250 µs / 46 µs, 223 µs | 0 | pass |
| Valkey + zram lz4 | 198k | 264k | 258k | 268k | 44 µs, 765 µs / 50 µs, 1.4 ms | 0 | pass |
| Valkey + zswap lz4, shrinker off | 197k | 263k | 259k | 267k | 45 µs, 195 µs / 46 µs, 144 µs | 0 | pass |
| Valkey + zswap lz4 (default shrinker) | 190k | 265k | 258k | 267k | 49 µs, 1.8 ms / 48 µs, 237 µs | 0 | pass |
| Valkey + zram zstd -1 | 182k | 259k | 254k | 267k | 53 µs, 142 µs / 55 µs, 148 µs | 0 | pass |
| Valkey + disk swap | 49k | 176k | 178k | 260k | 38.9 ms, 74.1 ms / 37.5 ms, 70.5 ms | 16 | pass |
| Dragonfly 2.1, tiered to SSD | 709k | 803k | 779k | 775k | 203 µs, 434 µs / 250 µs, 2.9 ms | 0 | pass |
| Garnet 2.2.14, tiered to SSD | 194k-291k ‡ | 752k | 874k | 534k | 273 µs, 913 µs / 272 µs, 701 µs | 0 | pass |
| Kvrocks 2.17, lz4 | 280k | 442k | 329k | 345k | 62 µs, 81 µs / 53 µs, 69 µs | 0 | pass |
| Kvrocks 2.17 (shipped config) | 192k | 360k | 250k | 269k | 78 µs, 114 µs / 81 µs, 137 µs | 0 | pass |
| Pika 4.0.4 | 140k-208k ‡ | 432k | 439k | 513k | 112 µs, 172 µs / 127 µs, 245 µs | 18 | pass |
| Lavik 0.3.2 | 390k | 452k | 383k | 376k | 157 µs, 319 µs / 174 µs, 370 µs | 0 | pass |
| TidesKV 0.1, sync none | 208k ¹ | 344k ¹ | 400k ¹ | 456k | 210 µs, 19.2 ms ¹ | 37 | not run (server down) |

#### 64 GB of data, new host

| Configuration | Uniform | Zipfian | Hotspot | Normal | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Stall s | Check |
|---|---|---|---|---|---|---|---|
| Valkey + client-side lz4 | 276k | 292k | 283k | 282k | 30 µs, 46 µs / 30 µs, 46 µs | 0 | pass |
| Valkey + client-side zstd 3 | 280k | 297k | 286k | 284k | 30 µs, 46 µs / 30 µs, 46 µs | 0 | pass |
| Valkey io-threads 6 + zram lz4 | 218k | 600k | 485k-708k ‡ | 538k-706k ‡ | 938 µs, 3.5 ms / 123 µs, 2.8 ms | 0 | pass |
| Valkey + zram lz4 | 150k | 235k | 241k | 217k-258k ‡ | 65 µs, 547 µs / 64 µs, 472 µs | 0 | pass |
| Valkey + zswap lz4, shrinker off | 144k | 228k | 235k | 243k | 65 µs, 1.2 ms / 68 µs, 280 µs | 0 | pass |
| Valkey + zswap lz4 (default shrinker) | 137k | 195k-228k ‡ | 231k | 220k-259k ‡ | 352 µs, 46.3 ms / 112 µs, 712 µs | 2 | pass |
| Valkey + zram zstd -1 | 125k | 222k | 235k | 254k | 85 µs, 1.2 ms / 78 µs, 264 µs | 0 | pass |
| Valkey + disk swap | 19k | 71k | 107k | 244k | missed | 600 | pass |
| Dragonfly 2.1, tiered to SSD | 546k | 786k | 763k | 768k | 291 µs, 2.3 ms / 295 µs, 1.7 ms | 0 | pass |
| Garnet 2.2.14, tiered to SSD | 124k-230k ‡ | 415k-684k ‡ | 819k | 158k-872k ‡ | 307 µs, 1.3 ms / 307 µs, 1.5 ms | 0 | pass |
| Kvrocks 2.17, lz4 | 263k | 411k | 291k | 308k | 97 µs, 195 µs / 70 µs, 140 µs | 0 | pass |
| Kvrocks 2.17 (shipped config) | 179k | 330k | 196k | 225k | 89 µs, 144 µs / 96 µs, 167 µs | 0 | pass |
| Pika 4.0.4 | 125k | 405k | 437k | 443k | 299 µs, 866 µs / 173 µs, 441 µs | 4 | pass |
| Lavik 0.3.2 | 403k | 474k | 396k | 388k | 156 µs, 264 µs / 158 µs, 271 µs | 0 | pass |
| TidesKV 0.1, sync none | 110k | 287k | 136k-380k ‡ | 286k-355k ‡ | 244 µs, 1.5 ms / 14.5 s, 15.3 s | 84 | pass |

### Old host (Xeon E-2286G, SATA SSD), fixed 1 KiB values

#### 20 GB of data, old host

| Configuration | Threads | Uniform | Zipfian | Pipelined (8) | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Server CPU µs/op | Stall s | Check |
|---|---|---|---|---|---|---|---|---|
| Valkey 9.2, 1 thread | 1 main thread | 148k | 151k | 600k | 71 µs, 114 µs / 71 µs, 95 µs | 6.8 | 0 | - |
| Valkey 9.2, io-threads 6 | main + 5 I/O threads | 480k | 475k † | 814k | 67 µs, 196 µs / 66 µs, 196 µs | 12.5 | 0 | - |
| Redis 8.12, 1 thread | 1 main thread | 148k | 152k | 609k | 71 µs, 125 µs / 71 µs, 124 µs | 6.8 | 0 | - |
| Redis 8.12, io-threads 6 | main + 5 I/O threads | 414k | 419k | 1.14M | 146 µs, 199 µs / 146 µs, 181 µs | 12.2 | 0 | - |
| KeyDB 6.3.4 | 4 server threads | 355k | 378k | 656k | 116 µs, 206 µs / 88 µs, 173 µs | 11.5 | 0 | - |
| Dragonfly 2.1 | 6 proactor threads | 373k | 374k | 1.13M | 91 µs, 204 µs / 83 µs, 117 µs | 16.1 | 0 | - |
| Garnet 2.2.14 (in memory) | .NET thread pool | 403k | 403k | 2.13M | 90 µs, 126 µs / 90 µs, 126 µs | 14.9 | 0 | - |
| Kvrocks 2.17, lz4 | 6 workers | 124k | 172k | 178k | 218 µs, 388 µs / 196 µs, 659 µs | 48.1 | 0 | - |
| Kvrocks 2.17 (shipped config) | 6 workers | 100k | 161k | 134k | 404 µs, 1.9 ms / 332 µs, 1.5 ms | 59.8 | 0 | - |
| Pika 4.0.4 | 4 network + 6 worker threads | 149k | 194k | 240k | 148 µs, 206 µs / 167 µs, 243 µs | 38.4 | 2 | - |
| Lavik 0.3.2 | 6 shards | 70k | 65k-79k ‡ | 70k | 39.2 ms, 82.1 ms / 109.1 ms, 211.3 ms | 48.3 | 150 | - |
| TidesKV 0.1, sync none | 6 workers | 188k | 230k | 285k | 5.4 s, 7.2 s / 2.3 s, 4.2 s | 29.6 | 71 | - |

#### 40 GB of data, old host (32.1 GB RAM)

| Configuration | Uniform | Zipfian | Hotspot | Normal | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Stall s | Check |
|---|---|---|---|---|---|---|---|
| Valkey + client-side lz4 | 151k | 154k | 152k | 151k | 70 µs, 93 µs / 70 µs, 90 µs | 0 | - |
| Valkey + client-side zstd 3 | 150k | 152k | 150k | 151k | 72 µs, 109 µs / 71 µs, 94 µs | 0 | - |
| Valkey io-threads 6 + zram lz4 | 191k | 369k | 384k | 467k | 87 µs, 222 µs / 86 µs, 212 µs | 0 | - |
| Valkey + zram lz4 | 103k | 137k | 139k | 146k | 122 µs, 197 µs / 122 µs, 223 µs | 0 | - |
| Valkey + zswap lz4, shrinker off | 103k | 137k | 138k | 145k | 110 µs, 170 µs / 110 µs, 206 µs | 0 | - |
| Valkey + zswap lz4 (default shrinker) | 102k | 137k | 139k | 146k | 125 µs, 183 µs / 106 µs, 217 µs | 0 | - |
| Valkey + zram zstd -1 | 93k | 134k | 135k | 144k | 126 µs, 206 µs / 122 µs, 227 µs | 0 | - |
| Valkey + disk swap | 12k | 47k | 68k | 135k | missed | 675 | - |
| Dragonfly 2.1, tiered to SSD | 189k | 294k | 297k | 317k | 474 µs, 1.9 ms / 839 µs, 2.5 ms | 0 | - |
| Garnet 2.2.14, tiered to SSD | 101k | 272k | 305k | 309k | 2.9 ms, 43.8 ms / 2.9 ms, 44.2 ms | 0 | pass |
| Kvrocks 2.17, lz4 | 117k | 166k | 125k | 134k | 229 µs, 1.3 ms / 222 µs, 1.2 ms | 0 | - |
| Kvrocks 2.17 (shipped config) | 91k | 151k | 105k | 117k | 634 µs, 3.7 ms / 884 µs, 4.0 ms | 0 | - |
| Pika 4.0.4 | 79k | 155k | 155k | 192k | 6.1 s, 6.9 s / 5.3 s, 5.9 s | 242 | - |
| Lavik 0.3.2 | 75k | 79k | 68k | 73k | 7.1 ms, 46.6 ms / 48.4 ms, 109.6 ms | 37 | - |
| TidesKV 0.1, sync none | 129k-191k ‡ | 228k | 159k | 155k-181k ‡ | 140 µs, 158 µs / 126 µs, 148 µs | 56 | - |

#### 64 GB of data, old host (32.1 GB RAM)

| Configuration | Uniform | Zipfian | Hotspot | Normal | Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2) | Stall s | Check |
|---|---|---|---|---|---|---|---|
| Valkey + client-side lz4 | 151k | 153k | 151k | 151k | 71 µs, 110 µs / 70 µs, 94 µs | 0 | - |
| Valkey + client-side zstd 3 | 151k | 153k | 151k | 152k | 70 µs, 99 µs / 70 µs, 99 µs | 0 | - |
| Valkey io-threads 6 + zram lz4 | 121k | 284k | 333k | 315k-446k ‡ | 109 µs, 1.2 ms / 103 µs, 337 µs | 0 | - |
| Valkey + zram lz4 | 83k | 125k | 132k | 137k | 128 µs, 258 µs / 165 µs, 315 µs | 0 | - |
| Valkey + zswap lz4, shrinker off | 81k | 123k | 131k | 135k | 140 µs, 293 µs / 140 µs, 315 µs | 0 | - |
| Valkey + zswap lz4 (default shrinker) | 62k-81k ‡ | 122k | 131k | 137k | 431 µs, 759 µs / 288 µs, 647 µs | 0 | - |
| Valkey + zram zstd -1 | 70k | 120k | 129k | 142k | 162 µs, 458 µs / 227 µs, 1.5 ms | 0 | - |
| Valkey + disk swap | 4k-5k ‡ | 18k | 37k | 122k | missed | 1210 | - |
| Dragonfly 2.1, tiered to SSD | 106k | 265k | 293k | 290k | 1.8 ms, 2.9 ms / 1.7 ms, 2.9 ms | 0 | - |
| Garnet 2.2.14, tiered to SSD | 70k | 213k | 274k | 54k-247k ‡ | 28.3 ms, 77.1 ms / 23.3 ms, 66.6 ms | 78 | - |
| Kvrocks 2.17, lz4 | 109k | 155k | 117k | 126k | 231 µs, 2.0 ms / 211 µs, 1.3 ms | 22 | - |
| Kvrocks 2.17 (shipped config) | 88k | 138k | 92k | 104k | 1.1 ms, 27.6 ms / 1.1 ms, 6.1 ms | 1 | - |
| Pika 4.0.4 | 57k | 147k | 135k | 143k | 12.4 s, 13.4 s / 10.0 s, 10.5 s | 283 | - |
| Lavik 0.3.2 | 71k | 77k | 71k | 75k | 3.4 ms, 6.5 ms / 73.2 ms, 148.9 ms | 71 | - |
| TidesKV 0.1, sync none | 61k-87k ‡ | 154k | 151k-183k ‡ | 158k-211k ‡ | 2.1 s, 3.3 s / 10.1 ms, 163.8 ms | 66 | - |



## Notes

### Garnet in-memory mode loses keys with variable-size values

Garnet keeps values in an append-only log; `-m` sets how much of it stays in memory. With fixed-size values, a SET
overwrites the record in place and the log grows slowly. With variable sizes, most SETs append a new record, the
log fills its memory and, without `--storage-tier`, the oldest pages are dropped: in the 20 GB log-normal run
3-34% of GETs returned "not found" for keys that were loaded and never deleted, and the correctness point failed
(59M of 117M GETs). These results are marked invalid; with `--storage-tier` Garnet keeps all data. Garnet's
default hash index (`-i 128m`) also overflowed at 57.5M keys (`MallocFixedPageSize<HashBucket> is full`); `-i 1g`
fixed it.

### Garnet with SSD tiering: unstable throughput (not rerun)

Tiered Garnet kept all data and passed every correctness check, but its throughput depended on how long a workload
had run and what had run before it. With the normal key distribution at 64 GB (fixed values), one round measured
158k ops/s after the settle phase stopped on a plateau at 135k; in the other, settle ran for 16 minutes while
throughput climbed steadily from 114k to 828k, and the round measured 872k. At 38 GB (log-normal) the same
workload measured 201k and 694k. Our reading is that Garnet becomes fast only once the hot keys are back in its
in-memory log (from SETs, since by default reads do not copy records back to memory), which takes many minutes and
is undone by the next uniform workload. Its results are shown as the range of the two rounds; they should not be
read as Garnet's steady-state performance. We did not rerun it.

### TidesKV stalls and memory growth

TidesKV (pre-1.0) is fast between stalls but stops serving for seconds at a time. Two problems were reported to
its authors: requests left unread in socket buffers while all workers wait in `epoll_wait`
([larderkv#2](https://github.com/EvgeniyPatlan/larderkv/issues/2)), and 2-4 s full stalls with 6-12 GB memory
jumps during compaction (value-log index), which eventually got it OOM-killed in the fixed-size 38 GB run
([larderkv#3](https://github.com/EvgeniyPatlan/larderkv/issues/3)). In the fixed-size 20 GB run the server also
stopped answering (0 ops/s) at the start of the second round, after about 2 hours; the cause was not recorded.
Results from a single round are marked ¹. Correctness checks found no wrong data.

### Memory headroom cliff

With data just over RAM, a few hundred MB decide the tail latency. With 40 GB on the main host (0.7 GB less RAM
than the old host) free memory sat at 0.2 GB instead of 0.6-1.2 GB, the kernel reclaimed memory inside Valkey's
page faults, and p99.9 at 50k ops/s rose from 0.2 ms to 1-2 ms with zram and to seconds with zswap (whose default
shrinker also started writing to the SSD). At 38 GB the stalls disappeared. At 2x RAM (64 GB) the kernel settles
into a balance with more headroom and the effect does not appear. Data: `data/aborted-v2-epyc4245p-40g-partial`.

### The zswap shrinker

`zswap.shrinker_enabled` (default `Y` on this kernel) writes compressed pages to the swap device under memory
pressure even when the pool has room. For a cache those pages are still read and become disk reads. With the
shrinker off zswap behaves like zram.
