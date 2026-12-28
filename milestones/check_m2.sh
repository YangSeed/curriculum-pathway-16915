#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
cand=${CANDIDATE_DIR:-reference}
out=$(bash verifier/run_verifier.sh "$cand" || true)
for c in c02_enroll_basic c03_enroll_invalid c04_start_lesson c05_complete_credits_idempotent c06_graduation_and_certificate c07_not_graduated_without_requirements; do
  echo "$out" | grep -q "PASS $c"
done
echo 'checkpoint M2 OK'
