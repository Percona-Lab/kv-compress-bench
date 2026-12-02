#!/usr/bin/env python3
"""Normalized protocol-v2 results, shared by tools/report_v2.py (RESULTS.md) and tools/build_site_v2.py (web page).

One row per (host, values, size, config, workload), aggregated over the rounds: mean throughput, per-round p99/p99.9,
stall seconds, settle steadiness, misses, server/client CPU, memory, and the correctness check of that config."""
import json, os, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")

# (study dir, host, values, size). Later entries replace earlier ones for the same config (reruns).
STUDIES = [
    ("v2-epyc4245p-20g", "epyc", "fixed", 20), ("v2-epyc4245p-38g", "epyc", "fixed", 38), ("v2-epyc4245p-64g", "epyc", "fixed", 64),
    ("v2var-epyc4245p-20g", "epyc", "lognormal", 20), ("v2var-epyc4245p-40g", "epyc", "lognormal", 38),
    ("v2var-epyc4245p-64g", "epyc", "lognormal", 64),
    ("v2var-epyc4245p-20g-garnet-tiered", "epyc", "lognormal", 20), ("v2var-epyc4245p-64g-garnet-index", "epyc", "lognormal", 64),
    ("v2-e2286g-20g", "xeon", "fixed", 20), ("v2-e2286g-40g", "xeon", "fixed", 40), ("v2-e2286g-64g", "xeon", "fixed", 64),
]
# results that must not be presented as performance numbers
INVALID = {("epyc", "lognormal", 20, "garnet|none"): "in-memory Garnet evicted 3-34% of keys (log memory full); see garnet-tiered"}

CONFIG = {  # key = "<group name>|<swap>": (label, family, threads note)
    "valkey|none": ("Valkey 9.2, 1 thread", "valkey", "1 main thread"),
    "valkey-io|none": ("Valkey 9.2, io-threads 6", "valkey", "main + 5 I/O threads"),
    "redis|none": ("Redis 8.12, 1 thread", "redis", "1 main thread"),
    "redis-io|none": ("Redis 8.12, io-threads 6", "redis", "main + 5 I/O threads"),
    "keydb|none": ("KeyDB 6.3.4", "keydb", "4 server threads"),
    "dragonfly|none": ("Dragonfly 2.1", "dragonfly", "6 proactor threads"),
    "garnet|none": ("Garnet 2.2.14 (in memory)", "garnet", ".NET thread pool"),
    "garnet-tiered|none": ("Garnet 2.2.14, tiered to SSD", "garnet", ".NET thread pool"),
    "dragonfly-tiered|none": ("Dragonfly 2.1, tiered to SSD", "dragonfly", "6 proactor threads"),
    "kvrocks|none": ("Kvrocks 2.17 (shipped config)", "kvrocks", "6 workers"),
    "kvrocks-lz4|none": ("Kvrocks 2.17, lz4", "kvrocks", "6 workers"),
    "pika|none": ("Pika 4.0.4", "pika", "4 network + 6 worker threads"),
    "lavik|none": ("Lavik 0.3.2", "lavik", "6 shards"),
    "tideskv-nosync|none": ("TidesKV 0.1, sync none", "tideskv", "6 workers"),
    "valkey|zram-lz4": ("Valkey + zram lz4", "zram", "1 main thread"),
    "valkey|zram-zstd-1": ("Valkey + zram zstd -1", "zram", "1 main thread"),
    "valkey|zswap-lz4": ("Valkey + zswap lz4 (default shrinker)", "zswap", "1 main thread"),
    "valkey-zswap-noshrink|zswap-lz4": ("Valkey + zswap lz4, shrinker off", "zswap", "1 main thread"),
    "valkey|disk": ("Valkey + disk swap", "disk", "1 main thread"),
    "valkey-client-lz4|disk": ("Valkey + client-side lz4", "client", "1 main thread"),
    "valkey-client-zstd3|disk": ("Valkey + client-side zstd 3", "client", "1 main thread"),
    "valkey-io|zram-lz4": ("Valkey io-threads 6 + zram lz4", "zram", "main + 5 I/O threads"),
}
WORKLOADS = ["uniform|closed", "zipfian:0.99|closed", "hotspot:0.1:0.9|closed", "normal:0.5:0.05|closed",
             "uniform|closed|pipe8", "uniform|rate50000", "zipfian:0.99|rate50000"]


def _intervals(study):
    out = {}
    p = os.path.join(DATA, study, "intervals.jsonl")
    if not os.path.exists(p):
        return out
    for line in open(p):
        r = json.loads(line)
        if r.get("type") == "interval" and r.get("phase") == "measure":
            d = out.setdefault(r["label"], [0, 0])
            d[1] += 1
            d[0] += r.get("max_us", 0) > 100_000
    return out


def _checks(study):
    out = {}
    p = os.path.join(DATA, study, "checks.jsonl")
    if os.path.exists(p):
        for line in open(p):
            r = json.loads(line)
            c = r.get("check") or {}
            key = r["label"].split("|")[0] + "|" + r["label"].split("|")[1]
            out[key] = {"gets": c.get("gets_checked", 0), "fail": c.get("fail", 0) + c.get("warmup_fail", 0), "exit": r.get("exit")}
    return out


def rows():
    agg = {}
    for study, host, values, size in STUDIES:
        p = os.path.join(DATA, study, "results.jsonl")
        if not os.path.exists(p):
            continue
        stalls, checks = _intervals(study), _checks(study)
        for line in open(p):
            r = json.loads(line)
            lab = r["label"].split("|")
            cfg = lab[0] + "|" + lab[1]
            wl = "|".join(x for x in lab[3:] if not (x.startswith("r") and not x.startswith("rate")))
            if cfg not in CONFIG or wl not in WORKLOADS:
                continue
            key = (host, values, size, cfg, wl)
            if key in agg and agg[key]["_study"] != study:
                agg[key] = None  # a later study (rerun) replaces the earlier one
            a = agg.get(key) or {"_study": study, "runs": []}
            s = r["summary"]
            sd = stalls.get(r["label"], [0, 0])
            a["runs"].append({"ops": s["ops_s"], "met": s.get("target_rate_met"), "p50": s["latency"]["all"]["p50_us"],
                              "p99": s["latency"]["all"]["p99_us"], "p999": s["latency"]["all"]["p999_us"],
                              "misses": s.get("misses", 0), "gets": s.get("get_s", 0) * s.get("measured_s", 0),
                              "srv_us": s["cpu"].get("server_cpu_us_per_op"), "cli_us": s["cpu"].get("client_cpu_us_per_op"),
                              "sat": s["cpu"].get("client_saturated"), "stall_s": sd[0], "secs": sd[1],
                              "steady": (r.get("settle") or {}).get("steady", True), "exit": r.get("exit", 0),
                              "rss_gb": s.get("system", {}).get("server_rss_kb", 0) / 1e6,
                              "swap_gb": s.get("system", {}).get("server_swap_kb", 0) / 1e6,
                              "used_gb": ((s.get("server_info_end") or {}).get("used_memory") or 0) / 1e9})
            a["check"] = checks.get(cfg)
            agg[key] = a
    out = []
    for (host, values, size, cfg, wl), a in agg.items():
        if a is None:
            continue
        runs = [x for x in a["runs"] if x["exit"] == 0 and x["ops"] > 0]
        label, fam, threads = CONFIG[cfg]
        row = {"host": host, "values": values, "size": size, "config": cfg, "label": label, "family": fam, "threads": threads,
               "wl": wl, "study": a["_study"], "rounds": len(a["runs"]), "ok_rounds": len(runs),
               "invalid": INVALID.get((host, values, size, cfg)), "check": a.get("check")}
        if runs:
            row.update({
                "ops": round(st.mean(x["ops"] for x in runs)), "ops_min": round(min(x["ops"] for x in runs)), "ops_max": round(max(x["ops"] for x in runs)),
                "met": all(x["met"] for x in runs) if "rate" in wl else None,
                "p99": [round(x["p99"], 1) for x in runs], "p999": [round(x["p999"], 1) for x in runs],
                "p50": round(st.mean(x["p50"] for x in runs), 1),
                "miss_pct": round(100 * sum(x["misses"] for x in runs) / max(1, sum(x["gets"] for x in runs)), 3),
                "srv_us": round(st.mean(x["srv_us"] for x in runs if x["srv_us"]), 2) if any(x["srv_us"] for x in runs) else None,
                "cli_us": round(st.mean(x["cli_us"] for x in runs if x["cli_us"]), 2) if any(x["cli_us"] for x in runs) else None,
                "sat": any(x["sat"] for x in runs), "stall_s": sum(x["stall_s"] for x in runs), "secs": sum(x["secs"] for x in runs),
                "unsteady": sum(1 for x in runs if not x["steady"]),
                "rss_gb": round(max(x["rss_gb"] for x in runs), 1), "swap_gb": round(max(x["swap_gb"] for x in runs), 1),
                "used_gb": round(max(x["used_gb"] for x in runs), 1)})
            # rounds disagree: closed loop throughput >15% apart (the mean hides it; shown as a range)
            row["unstable"] = "closed" in wl and len(runs) > 1 and row["ops_max"] > 1.15 * row["ops_min"]
            row["single_round"] = len(runs) < len(a["runs"])
        out.append(row)
    return out


if __name__ == "__main__":
    rs = rows()
    print(len(rs), "rows")
    import collections
    print(collections.Counter((r["host"], r["values"], r["size"]) for r in rs))
    print([r for r in rs if r["config"] == "valkey|zram-lz4" and r["host"] == "epyc" and r["values"] == "lognormal" and r["size"] == 38][:1])
