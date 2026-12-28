#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 LC_ALL=C.UTF-8 TZ=UTC
case "${1:-all}" in
 --matrix) exec python3 -IB verifier/matrix.py;;
 --mutation) exec python3 -IB mutation/run.py;;
 --audit) exec python3 -IB verifier/audit.py;;
 --harbor-local) exec bash verifier/harbor-local.sh;;
 --candidate) exec bash verifier/run_verifier.sh "${2:?provide candidate directory}";;
 --checksums) exec sha256sum --check --quiet MANIFEST.sha256;;
 all)
  sha256sum --check --quiet verifier/expected.sha256
  python3 -IB verifier/check.py
  python3 -IB milestones/check_dag.py
  python3 -B starter/smoke.py
  bash "$0" --matrix
  bash "$0" --mutation
  bash "$0" --audit
  bash "$0" --harbor-local
  echo 'RESULT PASS curriculum-pathway';;
 *) echo 'Usage: bash verify.sh [--matrix|--mutation|--audit|--harbor-local|--candidate DIR|--checksums]' >&2; exit 2;;
esac
