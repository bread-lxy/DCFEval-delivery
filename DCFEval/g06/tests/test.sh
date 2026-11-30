#!/bin/sh
# Private test entry. Candidate artifacts are data; only /tests supplies code.
set -eu
mkdir -p /logs/verifier /tmp/dcfeval-verifier
printf '0.0\n' > /logs/verifier/reward.txt
cd /tests
exec env -i \
  PATH=/opt/dcfeval-venv/bin:/usr/bin:/bin \
  HOME=/tmp/dcfeval-verifier \
  LANG=C.UTF-8 LC_ALL=C.UTF-8 PYTHONPATH=/tests \
  /opt/dcfeval-venv/bin/python -m dcfbench.harbor_verifier \
  --contract /tests/verification.json \
  --output-dir /logs/verifier \
  --workbook /app/output.xlsx --bindings /app/bindings.json \
  --scenario-timeout 60
