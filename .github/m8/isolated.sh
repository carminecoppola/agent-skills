#!/usr/bin/env bash
# Phase B: never mount the checkout, the Docker socket or the runner's HOME.
set -euo pipefail
: "${M8_IMAGE:?}" "${RUNNER_TEMP:?}"
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ -z ${DOCKER_HOST:-} ]]
id=$(docker create --pull=never --network=none --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --user=10001:10001 --pids-limit=256 \
  --memory=3g --memory-swap=3g --cpus=2 --tmpfs /tmp:rw,exec,nosuid,nodev,size=512m,mode=1777 "$M8_IMAGE")
log=""
cleanup() {
  docker rm -f "$id" >/dev/null
  echo "M8 container removed"
  if [[ -n "$log" ]]; then rm -f -- "$log"; fi
}
trap cleanup EXIT
log=$(mktemp "$RUNNER_TEMP/m8-log.XXXXXXXX")
docker inspect "$id" | python3 -c '
import json, sys
obj, = json.load(sys.stdin)
host, cfg = obj["HostConfig"], obj["Config"]
assert host["NetworkMode"] == "none" and host["ReadonlyRootfs"]
assert not host["Privileged"] and not host["Binds"] and not host["VolumesFrom"]
assert not host["PortBindings"] and not host["Devices"]
assert set(host["Tmpfs"]) == {"/tmp"}
assert all(m["Type"] == "tmpfs" and m["Destination"] == "/tmp" for m in obj["Mounts"])
assert cfg["User"] == "10001:10001"
assert set(k.split("=", 1)[0] for k in cfg["Env"]) <= {"PATH"}
assert cfg["Entrypoint"][:2] == ["/usr/bin/env", "-i"]
print("M8 container policy verified before start")
'
timeout --kill-after=5s 150s docker start -a "$id" 2>&1 | tee "$log"
[[ $(docker inspect --format '{{.State.Status}}:{{.State.ExitCode}}:{{.State.OOMKilled}}' "$id") == exited:0:false ]]
grep -Fq 'test result: ok. 1 passed; 0 failed; 0 ignored' "$log"
grep -Fq 'M8 enforce=false posts=2 first_usage=true' "$log"
grep -Fq 'M8 enforce=true posts=1 first_usage=true' "$log"
echo 'M8 PASS: both HTTP oracles and terminal states passed'
