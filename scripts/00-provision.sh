#!/usr/bin/env bash
# Create the throwaway lab: two lab droplets (Ubuntu 24.04 = Linux 6.8, Ubuntu 26.04 = 7.x)
# and a peer for each, all tagged cgroup-tcp, behind a firewall that allows SSH only from
# this machine's public IP and any traffic between the tagged droplets.
# Needs doctl, an SSH key registered with DigitalOcean (SSH_KEY_ID) and ~$0.15/hour.
# For the Kubernetes runs we added a third lab + peer pair the same way (ubuntu-26-04-x64).
set -euo pipefail
TAG=cgroup-tcp
REGION=${REGION:-fra1}
SSH_KEY_ID=${SSH_KEY_ID:?set SSH_KEY_ID to your DigitalOcean SSH key id}
MYIP=$(curl -fsS https://ifconfig.me)

doctl compute tag create "$TAG" >/dev/null 2>&1 || true
if ! doctl compute firewall list --format Name --no-header | grep -qx "$TAG"; then
  doctl compute firewall create --name "$TAG" --tag-names "$TAG" \
    --inbound-rules "protocol:tcp,ports:22,address:${MYIP}/32 protocol:tcp,ports:all,tag:${TAG} protocol:udp,ports:all,tag:${TAG} protocol:icmp,tag:${TAG}" \
    --outbound-rules "protocol:tcp,ports:all,address:0.0.0.0/0,address:::/0 protocol:udp,ports:all,address:0.0.0.0/0,address:::/0 protocol:icmp,address:0.0.0.0/0,address:::/0" \
    --format ID,Name >/dev/null
fi

mk() { # name image size
  doctl compute droplet create "$1" --image "$2" --size "$3" --region "$REGION" \
    --ssh-keys "$SSH_KEY_ID" --tag-names "$TAG" --enable-private-networking --wait \
    --format Name,PublicIPv4,PrivateIPv4 --no-header
}
mk cgtcp-lab-68 ubuntu-24-04-x64 s-2vcpu-4gb &
mk cgtcp-lab-7x ubuntu-26-04-x64 s-2vcpu-4gb &
mk cgtcp-peer   ubuntu-26-04-x64 s-2vcpu-4gb &
mk cgtcp-peer2  ubuntu-26-04-x64 s-2vcpu-4gb &
wait
doctl compute droplet list --tag-name "$TAG" --format Name,PublicIPv4,PrivateIPv4 --no-header | tee .hosts
