#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CANDIDATE_DIR="$tmp/app" VERIFY_LOG_DIR="$tmp/logs"
mkdir -p "$CANDIDATE_DIR"
for label in empty starter oracle; do
  case "$label" in
    empty) want=0;;
    starter) cp -a environment/starter/. "$CANDIDATE_DIR/"; want=0;;
    oracle) bash solution/solve.sh; want=1;;
  esac
  bash tests/test.sh > "$tmp/$label.txt"
  got=$(cat "$VERIFY_LOG_DIR/reward.txt")
  if [ "$got" != "$want" ]; then cat "$tmp/$label.txt"; exit 1; fi
  echo "local harness $label reward=$got"
done
