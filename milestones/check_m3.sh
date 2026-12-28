#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
cand=${CANDIDATE_DIR:-reference}
out=$(bash verifier/run_verifier.sh "$cand" || true)
for c in c08_revise_validation c09_revise_mapping_merge_drop_add c10_revise_merge_rules c11_revise_dropped_credits_excluded c12_revise_certificate_uniqueness c13_revise_multiple_enrollments c14_revise_event_payloads; do
  echo "$out" | grep -q "PASS $c"
done
echo 'checkpoint M3 OK'
