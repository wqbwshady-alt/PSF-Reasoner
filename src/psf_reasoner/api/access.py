"""Access control and public-demo hardening for the workbench API.

Local development (no ``PSF_ACCESS_TOKEN`` and no public mode) stays open so
the CLI and examples can keep passing filesystem paths. A configured token
turns authentication on. Public mode refuses host paths. The container image
sets ``PSF_REQUIRE_ACCESS_TOKEN=1`` so it will not boot as an open service.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response

ACCESS_TOKEN_ENV = "PSF_ACCESS_TOKEN"
MODE_ENV = "PSF_WORKBENCH_MODE"
RATE_LIMIT_ENV = "PSF_RATE_LIMIT_PER_MINUTE"
REQUIRE_TOKEN_ENV = "PSF_REQUIRE_ACCESS_TOKEN"
COOKIE_SECURE_ENV = "PSF_COOKIE_SECURE"
COOKIE_NAME = "psf_access_token"

# Two 25 MB structure uploads plus multipart framing.
MAX_BODY_BYTES = 52 * 1024 * 1024
_PUBLIC_MODES = frozenset({"public", "demo"})

DEMO_CAVEAT = (
    "This demo is an evidence-gated mechanism tool, not a binding-affinity predictor. "
    "Confidence is uncalibrated."
)

_LEFTOVER_ABSOLUTE_PATH = re.compile(r"/(?:[\w .+\-]+/)+[\w .+\-]+")


class WorkbenchConfigError(RuntimeError):
    """Startup configuration that must not serve traffic."""


@dataclass(frozen=True)
class WorkbenchSettings:
    """Resolved workbench security settings."""

    mode: str
    access_token: str
    rate_limit_per_minute: int
    require_access_token: bool

    @property
    def public(self) -> bool:
        """True when host filesystem paths must be refused."""
        return self.mode == "public"

    @property
    def auth_required(self) -> bool:
        """True when a shared demo token is configured."""
        return bool(self.access_token)


def _clean(value: str | None) -> str:
    return (value or "").strip()


def resolve_settings(
    *,
    access_token: str | None = None,
    mode: str | None = None,
    rate_limit_per_minute: int | None = None,
) -> WorkbenchSettings:
    """Resolve mode, token, and rate limit from arguments and the environment.

    An explicit argument wins over the environment. Passing an empty
    ``access_token`` keeps authentication off even if the variable is set.
    When the token is set and mode is omitted, the workbench becomes public
    so a shared demo cannot still read arbitrary host paths.
    """
    token_source = os.environ.get(ACCESS_TOKEN_ENV) if access_token is None else access_token
    token = _clean(token_source)
    require = _clean(os.environ.get(REQUIRE_TOKEN_ENV)) == "1"
    if require and not token:
        raise WorkbenchConfigError(
            "Refusing to start: PSF_ACCESS_TOKEN must be set when "
            "PSF_REQUIRE_ACCESS_TOKEN=1. The public workbench will not run "
            "without a shared demo token."
        )

    mode_source = os.environ.get(MODE_ENV) if mode is None else mode
    raw_mode = _clean(mode_source).lower()
    if raw_mode in _PUBLIC_MODES:
        resolved_mode = "public"
    elif raw_mode == "local":
        resolved_mode = "local"
    elif raw_mode == "":
        resolved_mode = "public" if token else "local"
    else:
        raise WorkbenchConfigError("PSF_WORKBENCH_MODE must be 'local', 'public', or 'demo'.")

    if rate_limit_per_minute is not None:
        limit = rate_limit_per_minute
    else:
        raw_limit = _clean(os.environ.get(RATE_LIMIT_ENV))
        if raw_limit:
            try:
                limit = int(raw_limit)
            except ValueError as exc:
                raise WorkbenchConfigError(
                    "PSF_RATE_LIMIT_PER_MINUTE must be an integer (0 disables the limit)."
                ) from exc
        else:
            limit = 60 if resolved_mode == "public" else 0
    if limit < 0:
        raise WorkbenchConfigError("PSF_RATE_LIMIT_PER_MINUTE cannot be negative.")

    return WorkbenchSettings(
        mode=resolved_mode,
        access_token=token,
        rate_limit_per_minute=limit,
        require_access_token=require,
    )


def token_matches(presented: str, expected: str) -> bool:
    """Constant-time comparison of two token strings."""
    if not presented or not expected:
        return False
    presented_digest = hashlib.sha256(presented.encode("utf-8")).digest()
    expected_digest = hashlib.sha256(expected.encode("utf-8")).digest()
    return hmac.compare_digest(presented_digest, expected_digest)


def extract_presented_token(request: Request) -> str:
    """Read a demo token from the header or the workbench session cookie.

    Header values win so a fresh login can replace a stale cookie.
    Query-string tokens are ignored because they leak into access logs.
    """
    header = request.headers.get("x-psf-access-token", "").strip()
    if header:
        return header
    authorization = request.headers.get("authorization", "").strip()
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return request.cookies.get(COOKIE_NAME, "").strip()


def redact_text(text: str, upload_dir: Path, fixture_paths: dict[str, Path]) -> str:
    """Replace known server paths with upload or fixture labels."""
    updated = text
    for fixture_id, path in fixture_paths.items():
        for variant in (str(path), str(path.resolve())):
            if variant:
                updated = updated.replace(variant, f"fixture:{fixture_id}")
    root = str(upload_dir.resolve())

    def _upload_label(match: re.Match[str]) -> str:
        return f"upload:{Path(match.group(1)).name}"

    if root:
        updated = re.sub(re.escape(root) + r"/([^\s\"']+)", _upload_label, updated)
        updated = updated.replace(root, "upload:")
    if fixture_paths:
        fixture_root = str(next(iter(fixture_paths.values())).resolve().parent)
        if fixture_root:
            updated = updated.replace(fixture_root, "fixture:")
    return updated


def redact_payload(value: object, upload_dir: Path, fixture_paths: dict[str, Path]) -> object:
    """Walk a JSON-like payload and strip server paths from strings."""
    if isinstance(value, str):
        return redact_text(value, upload_dir, fixture_paths)
    if isinstance(value, tuple):
        return tuple(redact_payload(item, upload_dir, fixture_paths) for item in value)
    if isinstance(value, list):
        return [redact_payload(item, upload_dir, fixture_paths) for item in value]
    if isinstance(value, dict):
        return {key: redact_payload(item, upload_dir, fixture_paths) for key, item in value.items()}
    return value


def public_error_detail(detail: str, upload_dir: Path, fixture_paths: dict[str, Path]) -> str:
    """Remove server filesystem paths from a client-facing error."""
    scrubbed = redact_text(detail, upload_dir, fixture_paths)
    scrubbed = _LEFTOVER_ABSOLUTE_PATH.sub("[path]", scrubbed)
    scrubbed = scrubbed.strip()
    if not scrubbed:
        return "request could not be completed"
    return scrubbed


def cookie_secure_enabled() -> bool:
    """Honor ``PSF_COOKIE_SECURE=1`` when the browser reaches the app over HTTPS."""
    return _clean(os.environ.get(COOKIE_SECURE_ENV)) == "1"


_GATE_HTML = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>PSF-Reasoner demo access</title>
<style>
  body {{ font-family: sans-serif; background: #f2f4f7; color: #1a1a2e; margin: 0; }}
  main {{ max-width: 34rem; margin: 8vh auto; background: #fff; padding: 1.5rem;
          border-radius: 8px; box-shadow: 0 4px 16px rgba(0,0,0,.08); }}
  h1 {{ font-size: 1.15rem; margin: 0 0 .5rem; }}
  p {{ font-size: .9rem; line-height: 1.5; }}
  .caveat {{ background: #fffbeb; border: 1px solid #fcd34d; padding: .75rem;
             border-radius: 6px; font-size: .85rem; }}
  label {{ display: block; font-size: .8rem; margin: 1rem 0 .35rem; }}
  input {{ width: 100%; box-sizing: border-box; padding: .55rem .7rem;
           font: inherit; border: 1px solid #e2e6ed; border-radius: 6px; }}
  button {{ margin-top: .8rem; padding: .55rem .9rem; border: 0; border-radius: 6px;
            background: #0d1b2a; color: #fff; font: inherit; cursor: pointer; }}
  .error {{ color: #dc2626; min-height: 1.2rem; font-size: .85rem; }}
</style>
</head>
<body>
<main>
  <h1>PSF-Reasoner shared demo</h1>
  <p class="caveat">{DEMO_CAVEAT}</p>
  <p>Enter the shared demo access token. API clients can send
     <code>Authorization: Bearer &lt;token&gt;</code> or
     <code>X-PSF-Access-Token</code> instead of this form.
     <code>GET /health</code> does not require the token.</p>
  <form id="gate">
    <label for="token">Shared demo token</label>
    <input id="token" type="password" autocomplete="current-password" required />
    <button type="submit">Enter workbench</button>
    <p class="error" id="error"></p>
  </form>
</main>
<script>
document.getElementById("gate").addEventListener("submit", async (event) => {{
  event.preventDefault();
  const token = document.getElementById("token").value.trim();
  const error = document.getElementById("error");
  error.textContent = "";
  const response = await fetch("/access/session", {{
    method: "POST",
    headers: {{"Authorization": "Bearer " + token}},
  }});
  if (response.ok) {{
    window.location.reload();
    return;
  }}
  error.textContent = response.status === 403
    ? "That token was rejected."
    : "The workbench did not accept that token.";
}});
</script>
</body>
</html>
"""


def install_workbench_guards(api: FastAPI, settings: WorkbenchSettings) -> None:
    """Install body-size, rate-limit, and access-token checks.

    ``/health`` stays open for load balancers. Every other route requires
    the shared token when one is configured. The limit is per process and
    per immediate client IP.
    """
    hits: dict[str, deque[float]] = {}

    @api.middleware("http")
    async def _guard(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        length = request.headers.get("content-length")
        if length:
            try:
                announced = int(length)
            except ValueError:
                return _security_headers(JSONResponse({"detail": "invalid content-length"}, status_code=400))
            if announced > MAX_BODY_BYTES:
                return _security_headers(
                    JSONResponse(
                        {"detail": "request body exceeds the 52 MB limit"},
                        status_code=413,
                    )
                )

        if request.url.path != "/health" and _rate_limited(request, hits, settings):
            limited = JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
            limited.headers["Retry-After"] = "60"
            return _security_headers(limited)

        if settings.auth_required and request.url.path != "/health":
            presented = extract_presented_token(request)
            if not presented:
                return _security_headers(_reject(request, 401))
            if not token_matches(presented, settings.access_token):
                return _security_headers(_reject(request, 403))

        try:
            response = await call_next(request)
        except Exception:
            if not settings.public:
                raise
            return _security_headers(JSONResponse({"detail": "internal error"}, status_code=500))
        return _security_headers(response)


def _rate_limited(
    request: Request,
    hits: dict[str, deque[float]],
    settings: WorkbenchSettings,
) -> bool:
    limit = settings.rate_limit_per_minute
    if limit <= 0:
        return False
    now = time.monotonic()
    client = request.client.host if request.client is not None else "unknown"
    window = hits.setdefault(client, deque())
    while window and now - window[0] >= 60:
        window.popleft()
    if len(window) >= limit:
        return True
    window.append(now)
    if len(hits) > 4096:
        stale = [key for key, bucket in hits.items() if not bucket or now - bucket[-1] >= 60]
        for key in stale:
            del hits[key]
    return False


def _reject(request: Request, status_code: int) -> Response:
    if request.method == "GET" and request.url.path == "/":
        return HTMLResponse(
            _GATE_HTML,
            status_code=status_code,
            headers={"Cache-Control": "no-store"},
        )
    detail = "authentication required" if status_code == 401 else "invalid access token"
    response = JSONResponse({"detail": detail}, status_code=status_code)
    if status_code == 401:
        response.headers["WWW-Authenticate"] = "Bearer"
    return response


def _security_headers(response: Response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response
