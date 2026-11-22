#!/usr/bin/env bash
set -euo pipefail
missing=()
for tool in node npm uv python3 git docker gitleaks trivy curl jq shellcheck; do
  if ! command -v "$tool" >/dev/null 2>&1; then missing+=("$tool"); fi
done
if [ "${#missing[@]}" -ne 0 ]; then
  printf 'CI tool image is incomplete; missing: %s\n' "${missing[*]}" >&2
  echo 'Provision the maintained internal image recorded in docs/ci.md.' >&2
  exit 1
fi
python3 -c 'import sys; assert sys.version_info[:2] == (3, 12), "Expected Python 3.12"'
node -e 'if (process.versions.node.split(".")[0] !== "24") throw new Error("Expected Node 24 for checkout")'
check_version() {
  local tool=$1 expected=$2 actual=$3
  printf '%s version: %s (expected %s)\n' "$tool" "$actual" "$expected"
  if [[ "$actual" != "$expected" ]]; then
    echo "Provision the pinned tool image recorded in docs/ci.md." >&2
    return 1
  fi
}
check_version uv 0.13.5 "$(uv --version | cut -d ' ' -f 2)"
check_version npm 11.17.0 "$(npm --version)"
UV_PYTHON_DOWNLOADS=never uv python find 3.12 >/dev/null
check_version buildx v0.29.1 "$(docker buildx version | awk '{print $2}')"
# This image prints v8.30.1; accept the optional display prefix, not other versions.
gitleaks_version=$(gitleaks version)
check_version gitleaks 8.30.1 "${gitleaks_version#v}"
check_version trivy 0.76.1 "$(trivy --version | sed -n 's/^Version: //p')"
check_version shellcheck 0.11.0 "$(shellcheck --version | sed -n 's/^version: //p')"
docker info >/dev/null
