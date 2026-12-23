"""Browser preview entrypoint: serve the AetherWeave TUI over HTTP via textual-serve.

textual-serve is an optional dependency. The base ``textual`` package does NOT
ship the ``textual serve`` console command on its own — that's a separate
package (textual-serve) that contributes the ``Server`` class and the
``textual serve`` CLI. When neither is installed locally, fail closed with a
clean install hint rather than launching a missing binary.
"""

from __future__ import annotations

import shutil
import subprocess
import sys

APP_TARGET = "aetherweave.ui.app:AetherWeaveApp"
_DEFAULT_HOST = "localhost"
_DEFAULT_PORT = 8000

_INSTALL_HINT = (
    "Browser preview requires the textual-serve package, which isn't installed.\n"
    "It ships as an optional extra:\n"
    "  uv sync --extra web                # if you're using uv\n"
    "  python -m pip install textual-serve  # in the installed game environment\n"
    "Do not install aetherweave by name from PyPI; that is an unrelated project.\n"
    "Official game wheels: https://github.com/AnubisQuantumCipher/aetherweave-open/releases\n"
    "Then re-run `aetherweave-web` (or `textual serve aetherweave`)."
)


def _try_textual_serve_module() -> int | None:
    """Use textual-serve's Server programmatically if the module is importable."""
    try:
        from textual_serve.server import Server  # type: ignore[import-not-found]
    except ImportError:
        return None
    command = f"{sys.executable} -m textual run {APP_TARGET}"
    Server(command, host=_DEFAULT_HOST, port=_DEFAULT_PORT).serve()
    return 0


def _try_textual_dot_serve() -> int | None:
    """Older textual versions exposed a textual.serve helper on the package itself."""
    try:
        from textual.serve import serve as _serve  # type: ignore[import-not-found]
    except ImportError:
        return None
    _serve(APP_TARGET)
    return 0


def _try_console_command() -> int | None:
    """Last-chance: the `textual` console command might still be on PATH."""
    if shutil.which("textual") is None:
        return None
    completed = subprocess.run(
        ["textual", "serve", APP_TARGET],
        check=False,
    )
    return completed.returncode


def main() -> int:
    for attempt in (_try_textual_serve_module, _try_textual_dot_serve, _try_console_command):
        rc = attempt()
        if rc is not None:
            return rc

    print(_INSTALL_HINT, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
