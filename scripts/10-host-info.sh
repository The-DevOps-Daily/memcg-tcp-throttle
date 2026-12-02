#!/usr/bin/env bash
# On a lab host, as root: record what the runs depend on.
# Writes results/<kernel-tag>/00-host.txt (run from /root/cgtcp).
set -uo pipefail
OUT=${1:?usage: 10-host-info.sh <outdir>}
mkdir -p "$OUT"
{
echo "## date";            date -u +%FT%TZ
echo "## os";              . /etc/os-release; echo "$PRETTY_NAME"
echo "## kernel";          uname -r
echo "## cpu";             nproc; grep -m1 'model name' /proc/cpuinfo
echo "## memory";          free -m
echo "## swap";            swapon --show; cat /proc/swaps
echo "## zswap";           cat /sys/module/zswap/parameters/enabled 2>/dev/null
echo "## lru_gen";         cat /sys/kernel/mm/lru_gen/enabled 2>/dev/null
echo "## thp";             cat /sys/kernel/mm/transparent_hugepage/enabled
echo "## cgroup";          stat -fc %T /sys/fs/cgroup; cat /sys/fs/cgroup/cgroup.subtree_control
echo "## cmdline";         cat /proc/cmdline
echo "## memory.events keys in a fresh cgroup"
mkdir -p /sys/fs/cgroup/cgtcp-probe && cat /sys/fs/cgroup/cgtcp-probe/memory.events; rmdir /sys/fs/cgroup/cgtcp-probe
echo "## sysctl"
sysctl net.ipv4.tcp_rmem net.ipv4.tcp_wmem net.ipv4.tcp_mem net.ipv4.tcp_congestion_control \
  net.ipv4.tcp_moderate_rcvbuf net.core.rmem_max net.core.wmem_max net.ipv4.tcp_adv_win_scale \
  vm.dirty_ratio vm.dirty_background_ratio vm.swappiness vm.min_free_kbytes
echo "## HZ";              grep -E '^CONFIG_HZ=' /boot/config-"$(uname -r)"
echo "## memcg config";    grep -E '^CONFIG_MEMCG(_V1)?=' /boot/config-"$(uname -r)"
echo "## rtt to peer";     ping -c 20 -i 0.2 -q peer | tail -2
echo "## disk";            df -h /var/tmp | tail -1; lsblk -d -o NAME,SIZE,ROTA,MODEL | head -3
echo "## versions";        python3 --version; bpftrace --version; systemctl --version | head -1; ss -V
} > "$OUT/00-host.txt" 2>&1
cat "$OUT/00-host.txt"
