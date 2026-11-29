#!/bin/bash
# Reproduce the TidesKV memory blow-up seen at 38 GB (v2-epyc4245p-38g, 2026-11-28 22:45): load 28.3M x 1 KiB keys,
# then alternate normal / hotspot full-load phases while sampling memory every second. TidesKV is capped at 28 GB so a
# blow-up only kills TidesKV. Investigation run, not a published benchmark.
set -u
OUT=/root/results/investigate-tideskv-oom; mkdir -p $OUT
K=/root/kvbench/target/release/kvbench; D="--keys 28300000 --value-size fixed:1024 --value-random-pct 10"; C="--threads 6 --conns 12 --cpus 0,4,5,6,10,11"
bash /root/bench/kvctl.sh stop; bash /root/host/swapmode.sh none >/dev/null; bash /root/bench/kvctl.sh wipe tideskv
sync; echo 3 > /proc/sys/vm/drop_caches
KVB_MEMMAX=28G TIDESKV_OPTS="sync-mode=none" bash /root/bench/kvctl.sh start tideskv
PID=$(bash /root/bench/kvctl.sh pid)
$K load $D --threads 6 --conns 4 --cpus 0,4,5,6,10,11 --quiet > $OUT/load.json
python3 /root/bench/investigate/memwatch.py $PID $OUT/mem.jsonl &
MW=$!
for i in 1 2 3 4; do
  for w in "normal:0.5:0.05" "hotspot:0.1:0.9" "uniform" "zipfian:0.99"; do
    $K run $D $C --server-pid $PID --key-dist $w --time 300 --warmup 0 --label "oom|$i|$w" --quiet --out $OUT/intervals.jsonl > /dev/null 2>> $OUT/runs.err
    echo "$(date -u +%FT%TZ) round $i $w exit $?" >> $OUT/done.txt
    systemctl is-active -q kvbsrv || { echo "$(date -u +%FT%TZ) SERVER DIED" >> $OUT/done.txt; break 2; }
  done
done
kill $MW; journalctl -u kvbsrv --no-pager > $OUT/server.log 2>&1; journalctl -k --since "-6h" --no-pager | grep -iA40 "oom-kill\|invoked oom" > $OUT/oom-kernel.log
bash /root/bench/kvctl.sh stop
echo OOM-REPRO-DONE >> $OUT/done.txt
