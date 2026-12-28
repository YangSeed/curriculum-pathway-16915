#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python3 -B starter/smoke.py > /tmp/m1-smoke.log
out=$(bash verifier/run_verifier.sh starter || true)
echo "$out" | grep -q 'FAIL c01_prepare_indexes'
echo "$out" | grep -q 'FAIL c04_start_lesson'
echo 'baseline: starter fails index and start_lesson checks as expected'
echo 'checkpoint M1 OK'
