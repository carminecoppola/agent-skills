#!/usr/bin/env bash
# Phase A: run only on a fresh Linux x64 GitHub-hosted runner.
set -euo pipefail
export LC_ALL=C
: "${RUNNER_TEMP:?}" "${GITHUB_WORKSPACE:?}" "${M8_IMAGE:?}"
[[ $(uname -sm) == 'Linux x86_64' && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_OS:-} == Linux ]]
cd "$GITHUB_WORKSPACE"
pin=60f833706f78dd3b923817d27484e6c6b1d79684
[[ $(git rev-parse HEAD) == "$pin" && -z $(git status --porcelain --untracked-files=no) ]]
[[ $(python3 -c 'import tomllib; print(tomllib.load(open("codex-rs/rust-toolchain.toml","rb"))["toolchain"]["channel"])') == 1.99.1 ]]
[[ $(docker info --format '{{.OSType}}') == linux ]]
test -z "${DOCKER_HOST:-}"
test ! -e "$RUNNER_TEMP/m8"
mkdir -m 700 "$RUNNER_TEMP/m8"
stage="$RUNNER_TEMP/m8"
trap 'rm -rf -- "$stage"' EXIT
df -h .
free -h
cat /etc/os-release
uname -r
# Planning thresholds, not a guarantee of build size.
[[ $(df -Pk . | awk 'NR==2 {print $4}') -ge 12582912 ]] || { echo "Need 12 GiB free"; exit 1; }
[[ $(awk '/MemTotal/ {print $2}' /proc/meminfo) -ge 12582912 ]] || { echo "Need 12 GiB RAM"; exit 1; }
[[ ! -e codex-rs/app-server/tests/m8_native_budget.rs ]]
git apply --check ci/native-budget.patch
git apply ci/native-budget.patch
cmp ci/m8_native_budget.rs codex-rs/app-server/tests/m8_native_budget.rs
sha256sum ci/native-budget.patch codex-rs/Cargo.lock
rustup toolchain install 1.99.1 --profile minimal
rustc +1.99.1 -Vv
cargo +1.99.1 -V
cd codex-rs
[[ -f "$RUSTY_V8_ARCHIVE" && -f "$RUSTY_V8_SRC_BINDING_PATH" ]]
export CARGO_TARGET_DIR="$stage/target" CARGO_INCREMENTAL=0 CARGO_PROFILE_TEST_DEBUG=0
export CARGO_BUILD_JOBS=2 CARGO_PROFILE_DEV_DEBUG=0
export CARGO_NET_GIT_FETCH_WITH_CLI=true GIT_TERMINAL_PROMPT=0
export CARGO_HOME="$stage/cargo-home"
# This upstream revision fails a locked fetch. Allow only graph normalization
# in the disposable checkout and reject any new external package identity.
cp Cargo.lock "$stage/upstream.lock"
cargo +1.99.1 fetch --target x86_64-unknown-linux-gnu
python3 - "$stage/upstream.lock" <<'PY'
import hashlib, pathlib, sys, tomllib

def external(path):
    packages = tomllib.loads(path.read_text())["package"]
    return {(p["name"], p["version"], p["source"], p.get("checksum"))
            for p in packages if "source" in p}

original = external(pathlib.Path(sys.argv[1]))
resolved = external(pathlib.Path("Cargo.lock"))
added = resolved - original
if added:
    raise SystemExit("Unpinned package identities: " + repr(sorted((p[0], p[1]) for p in added)))
print("External packages retained:", len(resolved), "removed:", len(original - resolved))
digest = hashlib.sha256(pathlib.Path("Cargo.lock").read_bytes()).hexdigest()
print("Resolved lock SHA-256:", digest)
if digest != "865d4ab1e6c256759c66296455a975c7f22c86dfba7864bdda449fd07f762973":
    raise SystemExit("Unexpected normalized lockfile")
PY
git diff --stat -- Cargo.lock
git diff --exit-code -- Cargo.toml app-server/Cargo.toml
# --test selects just this integration target. Cargo also builds package binaries.
time cargo +1.99.1 test --locked --offline -p codex-app-server --test m8_native_budget \
  --no-run --message-format=json > "$stage/build.jsonl"
mkdir "$stage/context"
python3 - "$stage" <<'PY'
import json, pathlib, shutil, sys
root = pathlib.Path(sys.argv[1])
targets = []
for line in (root / "build.jsonl").read_text().splitlines():
    event = json.loads(line)
    if (event.get("reason") == "compiler-artifact" and event.get("executable")
            and event["target"]["name"] == "m8_native_budget"
            and event["target"]["kind"] == ["test"]):
        targets.append(pathlib.Path(event["executable"]))
assert len(targets) == 1 and targets[0].is_relative_to(root / "target")
for name, path in [("test", targets[0]), ("codex-app-server", root / "target/debug/codex-app-server")]:
    assert path.is_file() and not path.is_symlink()
    shutil.copyfile(path, root / "context" / name)
    (root / "context" / name).chmod(0o555)
PY
du -sh "$stage/target" "$stage/cargo-home"
df -h .
cd "$stage/context"
sha256sum test codex-app-server > SHA256SUMS
cat SHA256SUMS
cp "$GITHUB_WORKSPACE/ci/inside.sh" "$GITHUB_WORKSPACE/ci/Dockerfile" .
docker build --platform linux/amd64 --tag "$M8_IMAGE" --file Dockerfile .
docker image inspect "$M8_IMAGE" --format '{{.Id}}'
