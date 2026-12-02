#!/usr/bin/env python3
"""Tables for RESULTS.md (protocol v2) from tools/v2data.py. Usage: python3 tools/report_v2.py > tables.md"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2data

R = v2data.rows()
IDX = {(r["host"], r["values"], r["size"], r["config"], r["wl"]): r for r in R}
IN_RAM = ["valkey|none", "valkey-io|none", "redis|none", "redis-io|none", "keydb|none", "dragonfly|none", "garnet|none",
          "garnet-tiered|none", "kvrocks-lz4|none", "kvrocks|none", "pika|none", "lavik|none", "tideskv-nosync|none"]
BEYOND = ["valkey-client-lz4|disk", "valkey-client-zstd3|disk", "valkey-io|zram-lz4", "valkey|zram-lz4", "valkey-zswap-noshrink|zswap-lz4",
          "valkey|zswap-lz4", "valkey|zram-zstd-1", "valkey|disk", "dragonfly-tiered|none", "garnet-tiered|none", "kvrocks-lz4|none",
          "kvrocks|none", "pika|none", "lavik|none", "tideskv-nosync|none"]


def k(v):
    return f"{v/1000:.0f}k" if v < 1e6 else f"{v/1e6:.2f}M"


def us(v):
    if v >= 1e6:
        return f"{v/1e6:.1f} s"
    if v >= 1000:
        return f"{v/1000:.1f} ms"
    return f"{v:.0f} µs"


def get(h, vals, size, cfg, wl):
    return IDX.get((h, vals, size, cfg, wl))


def ops(r):
    if not r or "ops" not in r:
        return "-"
    if r.get("invalid"):
        return "invalid"
    s = f"{k(r['ops_min'])}-{k(r['ops_max'])} ‡" if r.get("unstable") else k(r["ops"])
    if r.get("single_round"):
        s += " ¹"
    if r.get("sat"):
        s += " †"
    return s


def lat(r):
    if not r or "ops" not in r:
        return "-"
    if r.get("invalid"):
        return "invalid"
    if not r["met"]:
        return "missed"
    if r.get("single_round"):
        return " / ".join(f"{us(a)}, {us(b)}" for a, b in zip(r["p99"], r["p999"])) + " ¹"
    return " / ".join(f"{us(a)}, {us(b)}" for a, b in zip(r["p99"], r["p999"]))


def check(h, vals, size, cfg):
    for wl in v2data.WORKLOADS:
        r = get(h, vals, size, cfg, wl)
        if r and r.get("check"):
            c = r["check"]
            if c["gets"] == 0:
                return "not run (server down)"
            return "pass" if c["fail"] == 0 and c["exit"] == 0 else f"FAIL ({c['fail']:,} of {c['gets']:,})"
    return "-"


def stalls(h, vals, size, cfg):
    tot = secs = 0
    for wl in v2data.WORKLOADS:
        r = get(h, vals, size, cfg, wl)
        if r and "stall_s" in r:
            tot += r["stall_s"]; secs += r["secs"]
    return f"{tot}" if secs else "-"


def table(title, cols, rows, note=None):
    o = [f"### {title}", ""]
    if note:
        o += [note, ""]
    o += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    o += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(o) + "\n"


def in_ram(h, vals, size=20):
    rows = []
    for cfg in IN_RAM:
        u = get(h, vals, size, cfg, "uniform|closed")
        if not u:
            continue
        rows.append([v2data.CONFIG[cfg][0], v2data.CONFIG[cfg][2], ops(u), ops(get(h, vals, size, cfg, "zipfian:0.99|closed")),
                     ops(get(h, vals, size, cfg, "uniform|closed|pipe8")), lat(get(h, vals, size, cfg, "uniform|rate50000")),
                     f"{u['srv_us']:.1f}" if u.get("srv_us") else "-", stalls(h, vals, size, cfg), check(h, vals, size, cfg)])
    return rows


def beyond(h, vals, size):
    rows = []
    for cfg in BEYOND:
        u = get(h, vals, size, cfg, "uniform|closed")
        if not u:
            continue
        rows.append([v2data.CONFIG[cfg][0], ops(u), ops(get(h, vals, size, cfg, "zipfian:0.99|closed")),
                     ops(get(h, vals, size, cfg, "hotspot:0.1:0.9|closed")), ops(get(h, vals, size, cfg, "normal:0.5:0.05|closed")),
                     lat(get(h, vals, size, cfg, "uniform|rate50000")), stalls(h, vals, size, cfg), check(h, vals, size, cfg)])
    return rows


C1 = ["Configuration", "Threads", "Uniform", "Zipfian", "Pipelined (8)", "Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2)",
      "Server CPU µs/op", "Stall s", "Check"]
C2 = ["Configuration", "Uniform", "Zipfian", "Hotspot", "Normal", "Uniform @ 50k ops/s: p99, p99.9 (round 1 / round 2)", "Stall s", "Check"]
NOTE = ("Throughput in ops/s at full load (mean of two rounds); † = the client used >90% of its CPUs, so the number is a lower bound; "
        "‡ = the two rounds differ by more than 15%, shown as the range of the two rounds instead of the mean; "
        "¹ = only one round completed (the server failed in the other). "
        "Stall s = measured seconds (all workloads, both rounds) in which a request waited >100 ms. Check = correctness point: "
        "every GET compared with the last SET sent for that key.")


def main():
    out = []
    out.append("## Log-normal value sizes (median 700 B, mean ~960 B, 32 B - 8 KiB)\n")
    out.append(table("20 GB of data (fits in RAM), new host", C1, in_ram("epyc", "lognormal"), NOTE))
    for size in (38, 64):
        out.append(table(f"{size} GB of data, new host (31.4 GB RAM)", C2, beyond("epyc", "lognormal", size)))
    out.append("## Fixed 1 KiB values\n")
    out.append(table("20 GB of data (fits in RAM), new host", C1, in_ram("epyc", "fixed")))
    for size in (38, 64):
        out.append(table(f"{size} GB of data, new host", C2, beyond("epyc", "fixed", size)))
    out.append("## Old host (Xeon E-2286G, SATA SSD), fixed 1 KiB values\n")
    out.append(table("20 GB of data, old host", C1, in_ram("xeon", "fixed")))
    for size in (40, 64):
        out.append(table(f"{size} GB of data, old host (32.1 GB RAM)", C2, beyond("xeon", "fixed", size)))
    print("\n".join(out))


if __name__ == "__main__":
    main()
