#!/usr/bin/env bash
# On a lab host, as root, from /root/cgtcp: run the main matrix.
#   scripts/20-run-matrix.sh <outdir> <lab-ip> <peer-ip> [reps] [config ...]
# Repetitions are interleaved (rep 1 of every config, then rep 2, ...), so a
# slow period on the host or the path does not land on one config.
set -uo pipefail
OUT=$1 LAB=$2 PEER=$3 REPS=${4:-3}
shift 4 2>/dev/null || shift $#
CONFIGS=("$@")
if [ ${#CONFIGS[@]} -eq 0 ]; then
  mapfile -t CONFIGS < <(python3 -c "
import importlib.util
s = importlib.util.spec_from_file_location('r', 'scripts/lib/run_one.py')
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
print('\n'.join(m.MAIN))")
fi
mkdir -p "$OUT"
LOG="$OUT/../20-run-matrix.log"
for rep in $(seq 1 "$REPS"); do
  for c in "${CONFIGS[@]}"; do
    echo "$(date -u +%FT%TZ) start $c r$rep" >> "$LOG"
    if timeout 300 python3 scripts/lib/run_one.py --config "$c" --rep "$rep" --out "$OUT" \
         --peer peer --lab-ip "$LAB" --peer-ip "$PEER" >> "$LOG" 2>&1; then
      echo "$(date -u +%FT%TZ) done  $c r$rep" >> "$LOG"
    else
      echo "$(date -u +%FT%TZ) FAIL  $c r$rep (exit $?)" >> "$LOG"
    fi
  done
done
echo "$(date -u +%FT%TZ) matrix finished" >> "$LOG"
