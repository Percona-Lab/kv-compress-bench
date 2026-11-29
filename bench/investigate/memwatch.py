#!/usr/bin/env python3
"""Every second: process memory (/proc status + smaps_rollup), TidesKV INFO memory/storage fields, cgroup memory;
all thread stacks (eu-stack) when RSS grew >2 GB since the last stack dump. usage: memwatch.py PID OUT"""
import json, os, subprocess, sys, time
pid, out = int(sys.argv[1]), sys.argv[2]
def kv(path):
    d = {}
    try:
        for l in open(path):
            p = l.split(":", 1)
            if len(p) == 2:
                d[p[0].strip()] = p[1].strip()
    except OSError:
        pass
    return d
last_stack_rss = 0
with open(out, "a") as fo:
    while os.path.exists(f"/proc/{pid}"):
        st = kv(f"/proc/{pid}/status"); sm = kv(f"/proc/{pid}/smaps_rollup")
        rss = int(st.get("VmRSS", "0 kB").split()[0])
        rec = {"ts": time.time(), "status": {k: st.get(k) for k in ("VmRSS", "RssAnon", "RssFile", "VmData", "Threads")},
               "smaps": {k: sm.get(k) for k in ("Rss", "Anonymous", "AnonHugePages", "Private_Dirty")}}
        try:
            cg = open("/sys/fs/cgroup/system.slice/kvbsrv.service/memory.current").read().strip()
            rec["cgroup_bytes"] = int(cg)
        except OSError:
            pass
        try:
            info = subprocess.run(["/opt/valkey-9.2.0/bin/valkey-cli", "-p", "6379", "info", "all"], capture_output=True, text=True, timeout=0.8).stdout
            rec["info"] = {l.split(":")[0]: l.split(":", 1)[1] for l in info.splitlines() if ":" in l and any(
                x in l for x in ("mem", "memtable", "cache", "flush", "compaction", "stall", "queue", "immutable", "sstable", "l0", "tier", "write"))}
        except Exception as e:
            rec["info"] = f"ERR {e}"
        if rss - last_stack_rss > 2_000_000:
            try:
                rec["stacks"] = subprocess.run(["eu-stack", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout
            except Exception as e:
                rec["stacks"] = f"ERR {e}"
            last_stack_rss = rss
        fo.write(json.dumps(rec) + "\n"); fo.flush()
        time.sleep(1)
