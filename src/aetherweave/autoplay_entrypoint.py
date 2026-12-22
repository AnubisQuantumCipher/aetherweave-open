"""Retired background ticker. Existing scheduled jobs cannot advance saves."""
from __future__ import annotations
import sys


def main(argv: list[str] | None = None) -> int:
    print("Background autoplay is retired; explicitly select a year plan.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
