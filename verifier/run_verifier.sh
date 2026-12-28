#!/bin/bash
set -eu
base=$(cd "$(dirname "$0")/.." && pwd)
exec timeout -k 5 180 python3 -IB "$base/tests/entry.py" "$@"
