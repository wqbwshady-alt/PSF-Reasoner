# Public workbench demo

This demo is an evidence-gated mechanism tool, not a binding-affinity predictor. Confidence is uncalibrated.

The image built from the repository `Dockerfile` serves the FastAPI workbench
in `src/psf_reasoner/api/` (the 3D page plus the analysis API). It is not
`cloud/Dockerfile`. That file builds the optional FPocket/cloud-compute
sidecar and is not the workbench.

Python 3.12 is the image runtime. The process listens on `0.0.0.0:8000`
via `python -m psf_reasoner.api.serve`, which starts uvicorn only after the
checks below succeed.

## Run

Do not put a real token in the image, a commit, or this file. Pass one at
runtime:

```bash
docker build -t psf-workbench .
docker run --rm -p 8000:8000 \
  -e PSF_ACCESS_TOKEN="$(openssl rand -hex 32)" \
  psf-workbench
```

The container exits immediately when `PSF_ACCESS_TOKEN` is unset or empty.
`PSF_REQUIRE_ACCESS_TOKEN=1` is set in the image, so starting uvicorn by hand
inside that image also refuses to come up open. `PSF_WORKBENCH_MODE=local` is
rejected by the entrypoint. Public mode does not accept server filesystem
paths.

Optional runtime settings:

| Variable | Image default | Role |
| --- | --- | --- |
| `PSF_ACCESS_TOKEN` | unset (refuses to start) | Shared demo token |
| `PSF_WORKBENCH_MODE` | `public` | `public` refuses host paths. `local` is dev-only |
| `PSF_RATE_LIMIT_PER_MINUTE` | `60` | Per-process, per-client-IP limit. `0` disables it. `/health` is exempt |
| `PSF_COOKIE_SECURE` | unset | Set to `1` when browsers reach the demo over HTTPS |
| `PORT` | `8000` | Port uvicorn binds |

Uploads are capped at 25 MB per structure file. A request body larger than
52 MB is rejected before parsing. Bundled examples are referenced by fixture
id, not by a host path:

- `hiv1-protease-wt-1sdt` (RCSB 1SDT)
- `hiv1-protease-v82a-1sdv` (RCSB 1SDV)

## How a collaborator authenticates

When `PSF_ACCESS_TOKEN` is set, every workbench and API route except
`GET /health` requires that token.

1. Open the published origin (for the command above, `http://localhost:8000`).
   The page prompts for the shared demo token and stores it in an HttpOnly
   cookie for 12 hours.
2. Or send the token on each API call, either
   `Authorization: Bearer <token>` or `X-PSF-Access-Token: <token>`.
   Query-string tokens are ignored.

A missing token is HTTP 401. A wrong token is HTTP 403. `GET /health` stays
open and reports `auth_required` and `mode`. It does not reveal the token.

```bash
curl -sS http://localhost:8000/health

curl -sS -H "Authorization: Bearer $PSF_ACCESS_TOKEN" \
  -F "reference_file=@structure.pdb" \
  -F "ligand=MK1" \
  -F "mutation=V82A" \
  -F "chain=A" \
  http://localhost:8000/v3/analyze-upload
```

JSON callers use `upload_id` (from a previous upload) or `fixture_id`. A
`path` field is rejected in public mode:

```bash
curl -sS -H "Authorization: Bearer $PSF_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"structure":{"fixture_id":"hiv1-protease-wt-1sdt"},"ligand":{"identifier":"MK1"},"mutation":{"notation":"V82A","chain":"A"}}' \
  http://localhost:8000/forward
```

Share the token with collaborators through a channel you control, then rotate
it by changing the environment variable and restarting. There is one shared
token, not a user account.

## Local development

With neither `PSF_ACCESS_TOKEN` nor `PSF_WORKBENCH_MODE` set, the workbench
stays local: no login, and host paths still work for CLI and example parity.

```bash
uvicorn psf_reasoner.api.app:app --reload
```

To exercise the public policy on your machine without Docker:

```bash
PSF_WORKBENCH_MODE=public PSF_ACCESS_TOKEN=dev-token \
  uvicorn psf_reasoner.api.app:app --reload
```

`PSF_WORKBENCH_MODE=local` together with a token still requires the token and
still allows host paths. Do not use that combination on a reachable host.
Setting the token without an explicit mode selects public mode.

## Still unsafe on the public internet

This image is a protected demo, not a hardened multi-tenant service.

- The token is shared. Anyone who has it can upload structures, run analysis,
  and read reports held in that process. Rotating it requires a restart.
- Reports and the V3 export cache live in process memory. Uploads live on the
  container disk for that process. They are shared by every holder of the
  token and disappear on restart. Report ids are deterministic 12-hex
  fingerprints of the request, not unguessable capabilities.
- The rate limit is per process and per immediate client IP. It is not a
  global quota. Behind a reverse proxy, clients can share one IP and one
  budget. A token holder can still spend CPU up to that limit. There is no
  distributed limiter, queue, or request timeout beyond what you put in front.
- The image does not terminate TLS. Put HTTPS in front of it, and set
  `PSF_COOKIE_SECURE=1` so the browser cookie is not sent over plain HTTP.
- Structure parsing uses gemmi on caller-supplied PDB/mmCIF. There is no
  malware scan. Parser bugs are in scope for untrusted uploads.
- The 3D view loads 3Dmol.js from `https://3Dmol.org`. That is a third-party
  script, and the page will not render structures if that host is blocked.
- Replicas do not share uploads, reports, or rate-limit counters.
- The separate cloud/FPocket service, if you deploy it, is a different image
  with its own exposure. This workbench image does not include it.
- Confidence values are uncalibrated heuristic weights. They are not Ki, Kd,
  IC50, or a resistance fold-change.
