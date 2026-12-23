#!/usr/bin/env bash
set -euo pipefail
# Local, disposable synthetic test only; no deployed endpoint or real identities.
log=$(mktemp)
node tests/mobile-preview.mjs --synthetic-test-only >"$log" 2>&1 &
pid=$!
cleanup() {
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    cat "$log"
    rm -f "$log"
}
trap cleanup EXIT
for ((i=0;i<30;i++)); do
    if grep -q 'SYNTHETIC ONLY' "$log"; then break; fi
    kill -0 "$pid" || exit 1
    sleep 1
done
grep -q 'SYNTHETIC ONLY' "$log"
python3 tests/mobile_preview_check.py
