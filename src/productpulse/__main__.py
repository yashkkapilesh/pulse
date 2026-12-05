"""Allow ``python -m productpulse``."""

from productpulse.cli import main

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
