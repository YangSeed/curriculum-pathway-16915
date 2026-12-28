#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
cand=${CANDIDATE_DIR:-reference}
out=$(bash verifier/run_verifier.sh "$cand" || true)
for c in c15_audit_and_read_budget c16_drain_outbox c17_snapshot_and_read_budget c18_invalid_calls_leave_no_state c19_parallel_enroll_and_complete; do
  echo "$out" | grep -q "PASS $c"
done
echo 'checkpoint M4 OK'
