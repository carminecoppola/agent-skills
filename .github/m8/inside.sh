#!/bin/bash
set -euo pipefail
umask 077
[[ $(id -u) == 10001 && $(id -g) == 10001 ]]
[[ $(ls -1 /sys/class/net) == lo ]]
awk 'NR > 1 && $1 != "lo" {exit 1}' /proc/net/route
awk 'NF && $NF != "lo" {exit 1}' /proc/net/ipv6_route
[[ ! -S /var/run/docker.sock && ! -S /run/docker.sock ]]
[[ ! -e /github && ! -e /workspace && ! -e /host && ! -e "$HOME" ]]
mkdir -m 700 "$HOME"
sha256sum -c SHA256SUMS
for binary in ./test ./codex-app-server; do
  libs=$(ldd "$binary")
  [[ "$libs" != *"not found"* ]]
done
echo 'M8 preflight: non-root, loopback only, no Docker socket, checksums verified'
# Only the test process and its descendants see this marker.
export M8_ISOLATED=1
exec ./test --exact native_rollout_budget --nocapture --test-threads=1
