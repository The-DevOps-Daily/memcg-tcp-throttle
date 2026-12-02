#!/usr/bin/env bash
# Prepare the peer and one lab host. Run from your workstation:
#   scripts/05-setup.sh <lab-public-ip> <peer-public-ip> <peer-private-ip>
# Peer: flow.py in /root/cgtcp and 20 ms of netem delay on its private interface.
# Lab: the repo in /root/cgtcp, bpftrace, 6 GiB of churn files and 3.25 GiB of
# prefill files in /var/tmp/cgtcp, and an SSH key the lab uses to start the peer.
set -euo pipefail
LAB=$1 PEER=$2 PEER_PRIV=$3
DELAY=${DELAY:-20ms}
ssh root@"$PEER" "mkdir -p /root/cgtcp/out && tc qdisc replace dev eth1 root netem delay $DELAY limit 100000 && tc qdisc show dev eth1"
scp -q scripts/lib/flow.py root@"$PEER":/root/cgtcp/flow.py

ssh root@"$LAB" 'mkdir -p /root/cgtcp'
tar -cf - scripts CLAIM.md | ssh root@"$LAB" 'tar -xf - -C /root/cgtcp'
ssh root@"$LAB" bash -s <<SETUP
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
cloud-init status --wait >/dev/null || true
apt-get -qq update >/dev/null
apt-get -qq install -y bpftrace >/dev/null
grep -q ' peer\$' /etc/hosts || echo "$PEER_PRIV peer" >> /etc/hosts
[ -f /root/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N '' -f /root/.ssh/id_ed25519
mkdir -p /var/tmp/cgtcp/churn /var/tmp/cgtcp/fill
for i in \$(seq -f %03g 0 23); do [ -s /var/tmp/cgtcp/churn/f\$i ] || dd if=/dev/zero of=/var/tmp/cgtcp/churn/f\$i bs=1M count=256 status=none; done
for i in \$(seq -f %03g 0 12); do [ -s /var/tmp/cgtcp/fill/f\$i ] || head -c 268435456 /dev/urandom > /var/tmp/cgtcp/fill/f\$i; done
sync
SETUP
ssh root@"$LAB" cat /root/.ssh/id_ed25519.pub | ssh root@"$PEER" 'cat >> /root/.ssh/authorized_keys'
ssh root@"$LAB" 'ssh -o StrictHostKeyChecking=accept-new -o BatchMode=yes peer true && echo lab-to-peer ok'
