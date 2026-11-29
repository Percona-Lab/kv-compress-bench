#!/bin/bash
# runs after the log-normal follow-up: Garnet tiered rerun (log-normal 20 GB), then the TidesKV OOM reproduction
while pgrep -f "^python3 /root/bench/study.py" >/dev/null || pgrep -f "^/bin/bash /root/bench/plans/v2var/run_var.sh" >/dev/null || pgrep -f "^/bin/bash /root/bench/queue.sh" >/dev/null; do sleep 60; done
python3 /root/bench/study.py /root/bench/plans/v2var/v2var-epyc4245p-20g-garnet-tiered.json > /root/results/v2var-epyc4245p-20g-garnet-tiered.out 2>&1
/root/bench/investigate/tideskv-oom.sh > /root/results/investigate-tideskv-oom.out 2>&1
