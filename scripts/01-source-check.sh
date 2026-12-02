#!/usr/bin/env bash
# Anywhere with curl: print the upstream kernel lines this repo relies on, at pinned tags
# (v7.4-rc5 was the newest tag on 2026-12-02).
# Writes results/01-source-check.txt.
set -euo pipefail
OUT=results/01-source-check.txt
RAW=https://raw.githubusercontent.com/torvalds/linux
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
show() { # tag file pattern [after]
  local f="$TMP/$(echo "$1-$2" | tr / _)"
  [ -s "$f" ] || curl -fsSL --retry 6 --retry-delay 20 --retry-all-errors "$RAW/$1/$2" -o "$f"; sleep 1
  echo "### $1 $2 /$3/"
  grep -n -A"${4:-0}" -E "$3" "$f" || echo "(no match)"
  echo
}
{
for tag in v6.8 v6.19 v7.0 v7.3 v7.4-rc5; do
  echo "================ $tag"
  show $tag mm/vmpressure.c 'vmpressure_win =|vmpressure_level_med =|mem_cgroup_is_root\(memcg\)|level > VMPRESSURE_LOW|socket_pressure' 1
  show $tag mm/vmpressure.c 'static enum vmpressure_levels vmpressure_calc_level' 22
  show $tag mm/vmpressure.c 'spin_lock\(&vmpr->sr_lock\);' 8
  show $tag include/net/tcp.h 'static inline void tcp_adjust_rcv_ssthresh' 3
  show $tag include/net/tcp.h 'static inline bool tcp_under_memory_pressure' 10
  show $tag net/ipv4/tcp_input.c 'room = min_t\(int, tp->window_clamp' 6
  show $tag net/ipv4/tcp_input.c 'Under pressure:' 4
  show $tag net/ipv4/tcp_input.c 'static bool tcp_should_expand_sndbuf' 14
  show $tag include/linux/memcontrol.h 'MEMCG_SOCK_THROTTLED|socket_pressure = jiffies \+ HZ|jiffies_64\(\) \+ HZ'
  show $tag include/linux/memcontrol.h 'static inline bool mem_cgroup_under_socket_pressure' 12
  show $tag include/net/sock.h 'MEMCG_SOCK_THROTTLED' 1
  show $tag Documentation/admin-guide/cgroup-v2.rst 'sock_throttled' 2
done
} > "$OUT"
echo "wrote $OUT ($(wc -l < "$OUT") lines)"
