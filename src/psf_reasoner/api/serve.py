"""Process entrypoint for the public workbench container.

This module is the deploy path. It refuses to start unless a shared demo
token is configured, and it forces public mode so the image cannot come up
as an open local workbench that accepts host filesystem paths.

The scientific scope of the served demo: this is an evidence-gated mechanism
tool, not a binding-affinity predictor. Confidence is uncalibrated.
"""

from __future__ import annotations

import os
import sys

from psf_reasoner.api.access import ACCESS_TOKEN_ENV, MODE_ENV, REQUIRE_TOKEN_ENV


def ensure_public_demo_config() -> None:
    """Exit unless this process is allowed to serve the public demo."""
    token = os.environ.get(ACCESS_TOKEN_ENV, "").strip()
    if not token:
        print(
            "Refusing to start: PSF_ACCESS_TOKEN is required for the public "
            "workbench. Pass a long random token at runtime with -e. Do not "
            "bake the token into the image.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    mode = os.environ.get(MODE_ENV, "").strip().lower()
    if mode == "local":
        print(
            "Refusing to start: PSF_WORKBENCH_MODE=local is not allowed for the public workbench entrypoint.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    os.environ[MODE_ENV] = "public"
    os.environ[REQUIRE_TOKEN_ENV] = "1"


def _port() -> int:
    raw = os.environ.get("PORT", "8000").strip()
    try:
        port = int(raw)
    except ValueError:
        print(f"PORT must be an integer, got {raw!r}.", file=sys.stderr)
        raise SystemExit(1) from None
    if not 0 < port < 65536:
        print(f"PORT must be between 1 and 65535, got {port}.", file=sys.stderr)
        raise SystemExit(1)
    return port


def main() -> None:
    """Check the demo token, then serve uvicorn on 0.0.0.0."""
    ensure_public_demo_config()
    import uvicorn

    uvicorn.run(
        "psf_reasoner.api.app:app",
        host="0.0.0.0",
        port=_port(),
    )


if __name__ == "__main__":
    main()
