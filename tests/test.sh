#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
logs=${VERIFY_LOG_DIR:-/logs/verifier}
mkdir -p "$logs"
printf '0\n' > "$logs/reward.txt"
if timeout -k 5 180 python3 -IB "$here/entry.py" "${CANDIDATE_DIR:-/app}" > "$logs/result.txt" 2>&1; then
    printf '1\n' > "$logs/reward.txt"
fi
cat "$logs/result.txt"
