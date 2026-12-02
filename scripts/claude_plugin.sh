#!/usr/bin/env bash
# Build the Claude plugin directory package, and optionally validate it the way
# the directory reads it: as the committed root of its own Git checkout.
#
# Usage: bash scripts/claude_plugin.sh [--validate] OUT_DIR
#   OUT_DIR is replaced except for a .git folder, so it can be a checkout of
#   the claude-plugin branch. --validate needs `claude` on PATH.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_IMAGE="python@sha256:739e7213785e88c0f702dcdc12c0973afcbd606dbf021a589cab77d6b00b579d"

validate=false
if [[ "${1:-}" == "--validate" ]]; then
    validate=true
    shift
fi
if [[ $# -ne 1 ]]; then
    echo "Usage: bash scripts/claude_plugin.sh [--validate] OUT_DIR" >&2
    exit 2
fi

mkdir -p "$1"
OUT_DIR="$(cd "$1" && pwd)"

docker run --rm \
    -e HOST_UID="$(id -u)" \
    -e HOST_GID="$(id -g)" \
    -v "$REPO_ROOT:/work:ro" \
    -v "$OUT_DIR:/out" \
    -w /work \
    "$PYTHON_IMAGE" \
    sh -euc '
        pip install -q --root-user-action=ignore --require-hashes -r scripts/requirements.txt
        PYTHONDONTWRITEBYTECODE=1 python3 scripts/claude_plugin.py --out /out
        chown -R "$HOST_UID:$HOST_GID" /out
    '

if [[ "$validate" == true ]]; then
    check_dir="$(mktemp -d)"
    trap 'rm -rf "$check_dir"' EXIT
    (cd "$OUT_DIR" && tar --exclude=./.git -cf - .) | (cd "$check_dir" && tar -xf -)
    git -C "$check_dir" init -q
    git -C "$check_dir" add -A
    git -C "$check_dir" -c user.name=validate -c user.email=validate@localhost commit -q -m validate
    claude plugin validate "$check_dir" --strict --profile directory
fi
