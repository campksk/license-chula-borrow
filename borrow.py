"""Backward-compatible command-line entry point."""

import sys

from license_chula_borrow.config import ConfigurationError, load_settings
from license_chula_borrow.renewal import run_forever, run_once


def main() -> int:
    try:
        settings = load_settings()
    except (ConfigurationError, OSError) as exc:
        print("Configuration error: {}".format(exc), file=sys.stderr)
        return 2

    if settings.run_forever:
        try:
            run_forever(settings)
        except KeyboardInterrupt:
            print("\nAuto-renew stopped by user.")
        return 0

    success = run_once(settings)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
