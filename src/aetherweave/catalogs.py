"""Resolve bundled catalogs in an installed wheel or the canonical source tree."""

from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent


def catalog_path(name: str) -> Path:
    """Use the package-local copy when installed, never the working directory."""
    if not name.endswith(".yaml") or Path(name).name != name:
        raise ValueError("invalid catalog name")
    bundled = _PACKAGE / "data"
    if bundled.is_dir():
        return bundled / name
    # A source checkout and the native Sites bundle retain the canonical data/
    # layout alongside src/. Do not search unrelated directories or CWD.
    if _PACKAGE.parent.name == "src":
        return _PACKAGE.parent.parent / "data" / name
    return bundled / name

def diagnostics_module(name: str):
    """Import a packaged diagnostic, or its canonical checkout implementation."""
    from importlib import import_module
    import sys

    if name not in {"sim_harness", "auditor"}:
        raise ValueError("unknown diagnostics module")
    if (_PACKAGE / "diagnostics").is_dir():
        return import_module(f"aetherweave.diagnostics.{name}")
    if _PACKAGE.parent.name == "src":
        root = str(_PACKAGE.parent.parent)
        if root not in sys.path:
            sys.path.insert(0, root)
        return import_module(f"scripts.{name}")
    raise ImportError("AetherWeave diagnostics are missing from this installation")
