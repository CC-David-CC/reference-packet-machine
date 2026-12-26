#!/usr/bin/env bash
# Check a local checkout with no network or training dependencies.
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-python3}
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
"$python_bin" --version
"$python_bin" -BS -m unittest discover -s tests
"$python_bin" -BS -m examples.semantic_credit
trace=$(mktemp)
trap 'rm -f -- "$trace"' EXIT
"$python_bin" -BS -m packet_machine lookup examples/shared.jsonl > "$trace"
"$python_bin" -BS -m packet_machine verify "$trace" --case examples/shared.jsonl
if [[ -n ${SSS_CHECKOUT:-} ]]; then
    PYTHONPATH="$SSS_CHECKOUT" "$python_bin" -BS -m examples.check_sss --check-catalog
fi
