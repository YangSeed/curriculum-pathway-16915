#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
bash verify.sh --matrix
bash verify.sh --mutation
bash verify.sh --audit
echo 'checkpoint M5 OK'
