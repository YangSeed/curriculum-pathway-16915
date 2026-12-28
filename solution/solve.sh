#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cp "$here/pathway.py" "$here/runbook.md" "${CANDIDATE_DIR:-/app}/"
