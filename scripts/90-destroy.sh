#!/usr/bin/env bash
# From your workstation: delete every droplet tagged cgroup-tcp and the firewall,
# then show that nothing tagged is left.
set -euo pipefail
TAG=cgroup-tcp
doctl compute droplet delete --tag-name "$TAG" --force || true
FW=$(doctl compute firewall list --format ID,Name --no-header | awk -v n="$TAG" '$2 == n {print $1}')
[ -n "$FW" ] && doctl compute firewall delete "$FW" --force
sleep 10
echo "droplets tagged $TAG:"; doctl compute droplet list --tag-name "$TAG" --format Name,Status --no-header
echo "firewalls named $TAG:"; doctl compute firewall list --format Name --no-header | grep -x "$TAG" || echo none
