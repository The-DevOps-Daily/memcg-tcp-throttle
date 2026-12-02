#!/usr/bin/env bash
# On a lab host, as root, from /root/cgtcp, after the matrix:
#   scripts/25-demo.sh <outdir> <lab-ip> <peer-ip>
# Runs fetch-thrash once more and, 10 s after the cgroup first hits memory.high, runs the
# commands an operator would try. Every command and its output goes to
# <outdir>/25-demo.txt.
set -uo pipefail
OUT=$1 LAB=$2 PEER=$3
mkdir -p "$OUT"
LOG="$OUT/25-demo.txt"
: > "$LOG"
python3 scripts/lib/run_one.py --config fetch-thrash --rep 1 --out "$OUT/demo-run" \
  --peer peer --lab-ip "$LAB" --peer-ip "$PEER" > /dev/null 2>&1 &
RUN=$!
# wait until the thrash has the cgroup at its limit, then 10 s more
for _ in $(seq 1 120); do
  h=$(awk '$1 == "high" {print $2}' /sys/fs/cgroup/cgtcp/run/app/memory.events 2>/dev/null)
  [ "${h:-0}" -gt 0 ] && break
  sleep 0.5
done
sleep 10
run() { echo "\$ $*" >> "$LOG"; eval "$@" >> "$LOG" 2>&1; echo >> "$LOG"; }
run "uname -r"
run "nstat -az TcpExtTCPMemoryPressures"
run "grep -E '^(high|max|sock_throttled) ' /sys/fs/cgroup/cgtcp/run/app/memory.events"
run "grep -E '^(pgscan|pgsteal) ' /sys/fs/cgroup/cgtcp/run/app/memory.stat"
run "cat /sys/fs/cgroup/cgtcp/run/app/memory.pressure"
run "detect/clamped-sockets.sh 'dport = :5201'"
if [ ! -e /sys/fs/cgroup/cgtcp/run/app/memory.events ] || ! grep -q sock_throttled /sys/fs/cgroup/cgtcp/run/app/memory.events; then
  run "timeout 4 bpftrace detect/sockpress.bt 2>&1 | grep -E '^[0-9:]+$|\\[app\\]'"
fi
wait $RUN
echo "demo run exit: $?" >> "$LOG"
cat "$LOG"
