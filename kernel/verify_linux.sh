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
# Qualify the new goal actions and import integrity under the compiled authority,
# not merely under the portable Python profile. Fail if the imports resolve
# outside the exact staged native tree.
(
    cd "$dest/review"
    PYTHONPATH="$PWD/src:$PWD/integrations/chatgpt:$PWD/integrations/sites/native/source" python -c '
from pathlib import Path
import pytest
from aetherweave import authority
assert authority.PROFILE == "linux-m1-v1"
assert Path(authority.__file__).resolve().is_relative_to(Path.cwd())
raise SystemExit(pytest.main(["-q", "tests/test_shared_ambition_integration.py",
                              "tests/test_goal_integrity_audit.py", "tests/test_relationship_journey_core.py",
                              "tests/test_relationship_journey_integration.py", "tests/test_relationship_annual_isolation.py",
                              "tests/test_npc_agency_core.py", "tests/test_npc_agency_integration.py",
                              "tests/test_lifecycle_contract.py", "tests/test_recorded_event_evidence.py",
                              "tests/test_enduring.py",
                              "tests/test_shared_playtest_controls.py"]))
'
)
python kernel/tests/test_local_stdio.py "$PWD" python-v1
python kernel/tests/test_local_stdio.py "$dest/review" linux-m1-v1
echo "Candidate checks passed. Isolated review tree: $dest/review"
