#!/usr/bin/env bash
# List established TCP sockets whose rcv_ssthresh is at or below 4 x advmss,
# with the cgroup that owns each one. No bpftrace needed: ss -i shows
# rcv_ssthresh and advmss, and ss --cgroup shows the socket's cgroup (iproute2
# 5.9+ and kernel 5.7+). A socket that is idle or just started also has a small
# rcv_ssthresh, so look for flows that are moving data and stay here.
#   detect/clamped-sockets.sh            # all sockets
#   detect/clamped-sockets.sh 'sport = :443'
set -euo pipefail
FILTER=${1:-}
ss -tniH --cgroup state established ${FILTER:+"( $FILTER )"} | awk '
  /^[0-9]/ || /^[^ \t]/ { if (hdr != "") flush(); hdr = $0; info = ""; next }
  { info = info " " $0 }
  END { if (hdr != "") flush() }
  function flush(   a, s, cg, ssth, adv, rx) {
    s = hdr " " info
    cg = "?"; if (match(s, /cgroup:[^ ]+/)) cg = substr(s, RSTART + 7, RLENGTH - 7)
    ssth = 0; if (match(s, /rcv_ssthresh:[0-9]+/)) ssth = substr(s, RSTART + 13, RLENGTH - 13) + 0
    adv = 0;  if (match(s, /advmss:[0-9]+/)) adv = substr(s, RSTART + 7, RLENGTH - 7) + 0
    rx = 0;   if (match(s, /bytes_received:[0-9]+/)) rx = substr(s, RSTART + 15, RLENGTH - 15) + 0
    split(hdr, a, " ")
    if (adv > 0 && ssth > 0 && ssth <= 4 * adv)
      printf "CLAMPED  rcv_ssthresh=%d advmss=%d bytes_received=%d %s -> %s  cgroup=%s\n", ssth, adv, rx, a[3], a[4], cg
  }'
