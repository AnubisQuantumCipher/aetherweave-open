#!/bin/sh
# Use a fresh Linux x86_64 host with the three pinned tool directories on PATH.
# The official GNATprove gate is mandatory. Diagnostic tests can run separately.
set -eu
cd "$(dirname "$0")/.."
sh kernel/prove.sh
python kernel/tests/check_model.py
python kernel/tests/test_differential.py
python kernel/tests/test_successors.py
python kernel/tests/test_money.py
dest=$(mktemp -d)
python kernel/stage_linux.py "$dest/review"
python kernel/tests/test_engine_boundary.py "$dest/review"
python kernel/tests/test_authoritative.py "$dest/review"
AETHER_SOURCE="$dest/review" python -m pytest -q "$dest/review/tests/test_financial_transport.py"
python kernel/tests/test_local_stdio.py "$PWD" python-v1
python kernel/tests/test_local_stdio.py "$dest/review" linux-m1-v1
echo "Candidate checks passed. Isolated review tree: $dest/review"
