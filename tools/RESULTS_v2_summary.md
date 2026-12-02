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
