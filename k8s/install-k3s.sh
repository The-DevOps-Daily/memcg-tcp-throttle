#!/usr/bin/env bash
# On the 7.0 lab host, after the matrix: single-node k3s, pinned, and the image pulled.
set -euo pipefail
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="${K3S_VERSION:-v1.37.2+k3s1}" \
  INSTALL_K3S_EXEC="--disable traefik --disable metrics-server --disable servicelb" sh -
until kubectl get nodes 2>/dev/null | grep -q ' Ready'; do sleep 2; done
k3s ctr images pull docker.io/library/python:3.13-slim >/dev/null
kubectl version
