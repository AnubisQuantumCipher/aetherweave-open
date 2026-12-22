"""Pytest bootstrap.

Adds the repo root to ``sys.path`` so test modules can import ``scripts.*``
(the harness package lives outside ``src/`` to keep it out of the published
wheel while staying importable in development and CI).
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
