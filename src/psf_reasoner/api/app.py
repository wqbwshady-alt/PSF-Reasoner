"""FastAPI delivery adapter and analysis workbench.

Local mode (the default when no demo token is configured) still accepts
host filesystem paths so the CLI and examples keep working. Public mode
accepts only uploaded files and bundled fixture ids. When ``PSF_ACCESS_TOKEN``
is set, every route except ``GET /health`` requires that shared token.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from psf_reasoner.api.access import (
    COOKIE_NAME,
    DEMO_CAVEAT,
    WorkbenchSettings,
    cookie_secure_enabled,
    install_workbench_guards,
    public_error_detail,
    redact_payload,
    resolve_settings,
)
from psf_reasoner.api.exports import report_to_csv, report_to_json, report_to_pymol
from psf_reasoner.api.fixtures import (
    default_fixtures_dir,
    demo_fixture_index,
    resolve_demo_fixtures,
)
from psf_reasoner.application.ports import ReportLookupError, StructureInputError
from psf_reasoner.application.runner import AnalysisRunnerProtocol
from psf_reasoner.bootstrap import create_default_runner
from psf_reasoner.infrastructure.uploads import maintain_uploads, resolve_upload
from psf_reasoner.physical.identity import extract_protein_identity
from psf_reasoner.schemas.inputs import (
    AnalysisRequest,
    LigandSpec,
    MutationSpec,
    PhenotypeSpec,
    StructureInput,
)
from psf_reasoner.schemas.report import PSFReport

STATIC_DIR = Path(__file__).parent / "static"
UPLOAD_DIR = Path.cwd() / ".psf_uploads"
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
SUPPORTED_STRUCTURE_SUFFIXES = frozenset({".cif", ".mmcif", ".pdb"})

# Combined V3 analysis payloads, keyed by report_id. Process-local storage
# shared by every caller of this process (including everyone who holds the
# demo token). Lost on restart.
_V3_RESULTS: dict[str, dict] = {}

_PUBLIC_PATH_DETAIL = (
    "Public demo mode does not accept server filesystem paths. "
    "Upload a structure or pass upload_id or fixture_id."
)


def _resolve_structure_input(
    structure_input: StructureInput,
    upload_dir: Path,
    fixtures: dict[str, Path],
    *,
    public: bool,
) -> StructureInput:
    """Resolve a structure for an HTTP request.

    ``upload_id`` wins, then ``fixture_id``. A raw ``path`` is accepted only
    in local mode, and only when it points at a file that exists. Public mode
    refuses host paths even when the file is inside the upload directory.
    """
    if structure_input.upload_id:
        try:
            resolved = resolve_upload(structure_input.upload_id, upload_dir)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="upload_id not found",
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="invalid upload_id",
            ) from exc
        return StructureInput(
            path=str(resolved),
            upload_id=structure_input.upload_id,
            fixture_id=structure_input.fixture_id,
            format=structure_input.format,
            model_index=structure_input.model_index,
        )

    if structure_input.fixture_id:
        resolved = fixtures.get(structure_input.fixture_id)
        if resolved is None:
            if structure_input.fixture_id not in demo_fixture_index():
                detail = "unknown fixture_id"
            else:
                detail = "fixture is not available on this server"
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
        return StructureInput(
            path=str(resolved),
            fixture_id=structure_input.fixture_id,
            format=structure_input.format,
            model_index=structure_input.model_index,
        )

    if public:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_PUBLIC_PATH_DETAIL,
        )

    if structure_input.path is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="structure must provide upload_id, fixture_id, or path",
        )
    resolved = Path(structure_input.path).resolve()
    upload_root = upload_dir.resolve()
    inside_uploads = str(resolved).startswith(str(upload_root) + "/") or resolved == upload_root
    if inside_uploads or resolved.is_file():
        return structure_input

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            "Structure file not found. Upload the file via multipart form "
            "first, then reference it by upload_id, or provide a valid local path."
        ),
    )


def _resolve_request(
    request: AnalysisRequest,
    upload_dir: Path,
    fixtures: dict[str, Path],
    *,
    public: bool,
) -> AnalysisRequest:
    """Resolve every structure field without accepting public host paths."""
    mutant = request.mutant_structure
    return AnalysisRequest(
        structure=_resolve_structure_input(request.structure, upload_dir, fixtures, public=public),
        mutant_structure=_resolve_structure_input(mutant, upload_dir, fixtures, public=public)
        if mutant
        else None,
        ligand=request.ligand,
        mutation=request.mutation,
        phenotype=request.phenotype,
        study_context=request.study_context,
    )


def create_app(
    runner: AnalysisRunnerProtocol | None = None,
    upload_dir: Path | None = None,
    *,
    access_token: str | None = None,
    mode: str | None = None,
    rate_limit_per_minute: int | None = None,
    fixtures_dir: Path | None = None,
) -> FastAPI:
    """Build the workbench API.

    Explicit arguments override environment variables. The container image
    sets ``PSF_REQUIRE_ACCESS_TOKEN=1``, so importing this app without a
    token fails closed even if the entrypoint is bypassed.
    """
    settings = resolve_settings(
        access_token=access_token,
        mode=mode,
        rate_limit_per_minute=rate_limit_per_minute,
    )
    active_runner = runner or create_default_runner()
    _upload_dir = upload_dir or UPLOAD_DIR
    _upload_dir.mkdir(parents=True, exist_ok=True)
    _fixtures_dir = fixtures_dir if fixtures_dir is not None else default_fixtures_dir()
    _fixtures = resolve_demo_fixtures(_fixtures_dir)
    secure_cookie = cookie_secure_enabled()

    api = FastAPI(
        title="PSF-Reasoner API",
        version="0.1.0",
        description="Bidirectional physical-structural-functional reasoning. " + DEMO_CAVEAT,
    )
    install_workbench_guards(api, settings)

    def present_report(report: PSFReport) -> PSFReport:
        if not settings.public:
            return report
        redacted = redact_payload(report.model_dump(mode="json"), _upload_dir, _fixtures)
        return PSFReport.model_validate(redacted)

    def present_payload(payload: dict) -> dict:
        if not settings.public:
            return payload
        redacted = redact_payload(payload, _upload_dir, _fixtures)
        if not isinstance(redacted, dict):
            raise HTTPException(status_code=500, detail="internal error")
        return redacted

    def resolve(request: AnalysisRequest) -> AnalysisRequest:
        return _resolve_request(request, _upload_dir, _fixtures, public=settings.public)

    @api.get("/health")
    def health() -> dict[str, str | bool | int]:
        return {
            "status": "ok",
            "mode": settings.mode,
            "auth_required": settings.auth_required,
            "rate_limit_per_minute": settings.rate_limit_per_minute,
        }

    @api.post("/access/session")
    def open_session(response: Response) -> dict[str, str]:
        """Store a validated demo token in an HttpOnly cookie for the browser."""
        if not settings.auth_required:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
        response.set_cookie(
            COOKIE_NAME,
            settings.access_token,
            max_age=12 * 60 * 60,
            httponly=True,
            samesite="strict",
            secure=secure_cookie,
            path="/",
        )
        return {"status": "ok"}

    @api.get("/fixtures")
    def list_fixtures() -> dict:
        """List bundled demo structures by id. Server paths are not included."""
        catalog = demo_fixture_index()
        items = []
        for fixture_id in sorted(_fixtures):
            spec = catalog[fixture_id]
            items.append(
                {
                    "fixture_id": fixture_id,
                    "format": spec.format,
                    "description": spec.description,
                }
            )
        return {"fixtures": items}

    @api.get("/v3/status")
    def v3_status() -> dict:
        """V3 dataset status — case inventory and review state.

        Calibration-model audit numbers are NOT re-trained per request here;
        see pilot_validity_audit/ for the offline snapshot and its caveats.
        """
        from psf_reasoner.datasets.golden_cases import load_golden_cases
        from psf_reasoner.datasets.quality_control import run_dataset_qc

        cases = load_golden_cases()
        qc = run_dataset_qc(cases)
        return {
            "dataset": {
                "total_cases": qc.total_samples,
                "accepted": qc.accepted,
                "pending": qc.pending,
                "rejected": qc.rejected,
                "needs_clarification": qc.needs_clarification,
                "structure_pairs": qc.has_structure_pair,
                "with_ddg": qc.has_ddg,
                "protein_systems": qc.protein_systems,
                "sample_issues": qc.sample_issues[:20],
            },
            "calibration_note": (
                "calibration models are NOT trained per request.  Offline audit "
                "snapshot lives in pilot_validity_audit/; all report confidence "
                "values remain heuristic (uncalibrated)."
            ),
        }

    @api.get("/", include_in_schema=False)
    def workbench() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @api.post("/forward", response_model=PSFReport)
    def forward(request: AnalysisRequest) -> PSFReport:
        if request.mutation is None or request.phenotype is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="forward requires mutation and does not accept phenotype",
            )
        return present_report(_run(active_runner, resolve(request), settings, _upload_dir, _fixtures))

    @api.post("/reverse", response_model=PSFReport)
    def reverse(request: AnalysisRequest) -> PSFReport:
        if request.phenotype is None or request.mutation is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="reverse requires phenotype and does not accept mutation",
            )
        return present_report(_run(active_runner, resolve(request), settings, _upload_dir, _fixtures))

    @api.post("/analyze", response_model=PSFReport)
    def analyze(request: AnalysisRequest) -> PSFReport:
        if request.mutation is None or request.phenotype is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="analyze requires both mutation and phenotype",
            )
        return present_report(_run(active_runner, resolve(request), settings, _upload_dir, _fixtures))

    @api.post("/analyze-upload", response_model=PSFReport)
    async def analyze_upload(
        reference_file: Annotated[UploadFile, File(description="WT/reference PDB or mmCIF")],
        ligand: Annotated[str, Form()],
        mutation: Annotated[str, Form()],
        mutant_file: Annotated[UploadFile | None, File()] = None,
        chain: Annotated[str | None, Form()] = None,
        phenotype: Annotated[str | None, Form()] = None,
    ) -> PSFReport:
        reference_path = await _store_upload(reference_file, _upload_dir)
        mutant_path = (
            await _store_upload(mutant_file, _upload_dir)
            if mutant_file is not None and mutant_file.filename
            else None
        )
        request = AnalysisRequest(
            structure=StructureInput(path=str(reference_path), upload_id=reference_path.name),
            mutant_structure=StructureInput(path=str(mutant_path), upload_id=mutant_path.name)
            if mutant_path
            else None,
            ligand=LigandSpec(identifier=ligand),
            mutation=MutationSpec(notation=mutation, chain=chain or None),
            phenotype=PhenotypeSpec(name=phenotype) if phenotype else None,
        )
        return present_report(_run(active_runner, request, settings, _upload_dir, _fixtures))

    @api.post("/reverse-upload", response_model=PSFReport)
    async def reverse_upload(
        reference_file: Annotated[UploadFile, File(description="WT/reference PDB or mmCIF")],
        ligand: Annotated[str, Form()],
        phenotype: Annotated[str, Form()],
    ) -> PSFReport:
        reference_path = await _store_upload(reference_file, _upload_dir)
        request = AnalysisRequest(
            structure=StructureInput(path=str(reference_path), upload_id=reference_path.name),
            ligand=LigandSpec(identifier=ligand),
            phenotype=PhenotypeSpec(name=phenotype),
        )
        return present_report(_run(active_runner, request, settings, _upload_dir, _fixtures))

    @api.get("/reports/{report_id}", response_model=PSFReport)
    def get_report(report_id: str) -> PSFReport:
        try:
            report = active_runner.get_report(report_id)
        except ReportLookupError as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="report not found",
            ) from error
        return present_report(report)

    @api.get("/structure")
    def get_structure(
        upload_id: str | None = None,
        fixture_id: str | None = None,
        path: str | None = None,
    ) -> PlainTextResponse:
        """Serve a structure as PDB text for the 3D viewer.

        Public mode accepts ``upload_id`` or ``fixture_id`` only. Local mode
        still accepts a ``path`` inside the upload directory or the bundled
        examples directory.
        """
        import gemmi

        if upload_id:
            try:
                file_path = resolve_upload(upload_id, _upload_dir)
            except (FileNotFoundError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="upload_id not found") from exc
        elif fixture_id:
            file_path = _fixtures.get(fixture_id)
            if file_path is None:
                raise HTTPException(status_code=400, detail="unknown fixture_id")
        elif path:
            if settings.public:
                raise HTTPException(status_code=400, detail=_PUBLIC_PATH_DETAIL)
            file_path = Path(path).resolve()
            upload_root = _upload_dir.resolve()
            examples_root = _fixtures_dir.resolve()
            inside_uploads = str(file_path).startswith(str(upload_root) + "/") or file_path == upload_root
            inside_examples = str(file_path).startswith(str(examples_root) + "/")
            if not inside_uploads and not inside_examples:
                raise HTTPException(
                    status_code=403,
                    detail="only uploaded or bundled example structure files can be served",
                )
            if not file_path.is_file():
                raise HTTPException(status_code=404, detail="structure file not found")
        else:
            raise HTTPException(
                status_code=400,
                detail="upload_id, fixture_id, or path query parameter is required",
            )
        try:
            structure = gemmi.read_structure(str(file_path))
            pdb_text = structure.make_minimal_pdb()
            lines = [line for line in pdb_text.splitlines() if not line.startswith("ANISOU")]
            if lines and not lines[-1].startswith("END"):
                lines.append("END")
            pdb_text = "\n".join(lines)
        except Exception as exc:
            raise HTTPException(status_code=422, detail="failed to read structure") from exc
        return PlainTextResponse(pdb_text, media_type="text/plain")

    @api.post("/v3/analyze", response_model=dict)
    def v3_analyze(request: AnalysisRequest) -> dict:
        """V3 analysis — V2 report + structural context + causal graph + literature."""
        return _build_v3_payload(active_runner, request, _upload_dir, _fixtures, settings, present_payload)

    @api.post("/v3/analyze-upload", response_model=dict)
    async def v3_analyze_upload(
        reference_file: Annotated[UploadFile, File(description="WT/reference PDB or mmCIF")],
        ligand: Annotated[str, Form()],
        mutation: Annotated[str, Form()],
        mutant_file: Annotated[UploadFile | None, File()] = None,
        chain: Annotated[str | None, Form()] = None,
        phenotype: Annotated[str | None, Form()] = None,
    ) -> dict:
        """V3 analysis from multipart uploads — the main workbench entry point."""
        reference_path = await _store_upload(reference_file, _upload_dir)
        mutant_path = (
            await _store_upload(mutant_file, _upload_dir)
            if mutant_file is not None and mutant_file.filename
            else None
        )
        request = AnalysisRequest(
            structure=StructureInput(path=str(reference_path), upload_id=reference_path.name),
            mutant_structure=StructureInput(path=str(mutant_path), upload_id=mutant_path.name)
            if mutant_path
            else None,
            ligand=LigandSpec(identifier=ligand),
            mutation=MutationSpec(notation=mutation, chain=chain or None),
            phenotype=PhenotypeSpec(name=phenotype) if phenotype else None,
        )
        return _build_v3_payload(
            active_runner,
            request,
            _upload_dir,
            _fixtures,
            settings,
            present_payload,
            already_resolved=True,
        )

    @api.get("/export/{report_id}")
    def export_report(report_id: str, format: str = "json") -> PlainTextResponse:
        """Export a completed V3 analysis as JSON, CSV, or a PyMOL script."""
        payload = _V3_RESULTS.get(report_id)
        if payload is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "no exportable V3 analysis found for this report_id. "
                    "Run a V3 analysis first; exports live for the current "
                    "server session."
                ),
            )
        if settings.public:
            payload = present_payload(payload)
        if format == "json":
            content = report_to_json(payload)
            media_type = "application/json"
            filename = f"psf_report_{report_id}.json"
        elif format == "csv":
            content = report_to_csv(payload)
            media_type = "text/csv"
            filename = f"psf_report_{report_id}.csv"
        elif format == "pymol":
            content = report_to_pymol(payload)
            media_type = "text/plain"
            filename = f"psf_session_{report_id}.pml"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="format must be one of: json, csv, pymol",
            )
        return PlainTextResponse(
            content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @api.post("/admin/maintain-uploads")
    def maintain_uploads_endpoint() -> dict:
        """Remove expired and excess upload files. Disabled in public mode."""
        if settings.public:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="upload maintenance is disabled in public demo mode",
            )
        result = maintain_uploads(_upload_dir)
        return {"status": "ok", **result}

    maintain_uploads(_upload_dir)

    api.mount("/client", StaticFiles(directory=STATIC_DIR), name="client")
    return api


def _run(
    runner: AnalysisRunnerProtocol,
    request: AnalysisRequest,
    settings: WorkbenchSettings,
    upload_dir: Path,
    fixtures: dict[str, Path],
) -> PSFReport:
    try:
        return runner.run(request)
    except StructureInputError as error:
        detail = str(error)
        if settings.public:
            detail = public_error_detail(detail, upload_dir, fixtures)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=detail,
        ) from error


def _build_v3_payload(
    runner: AnalysisRunnerProtocol,
    request: AnalysisRequest,
    upload_dir: Path,
    fixtures: dict[str, Path],
    settings: WorkbenchSettings,
    present_payload: Callable[[dict], dict],
    *,
    already_resolved: bool = False,
) -> dict:
    """Run the full V3 analysis and store the combined payload for export.

    Protein identity comes from the structure header, not from the ligand
    abbreviation. When the identity cannot be determined, literature
    evidence stays empty rather than falling back to another protein.
    """
    from psf_reasoner.context.structural_context_builder import (
        StructuralContextBuilder,
    )
    from psf_reasoner.knowledge.literature_evidence import get_evidence_summary
    from psf_reasoner.reasoning.mechanism_generator import MechanismGenerator

    if request.mutation is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="v3/analyze requires a mutation (notation like V82A)",
        )
    public = settings.public
    resolved = request if already_resolved else _resolve_request(request, upload_dir, fixtures, public=public)
    v2_report = _run(runner, resolved, settings, upload_dir, fixtures)

    identity = extract_protein_identity(resolved.structure.path)
    family = identity.family_hint

    if resolved.mutant_structure is not None:
        ctx = StructuralContextBuilder().build(
            resolved,
            qc_report=v2_report.structure_qc,
            protein_family_hint=family,
        )
        graph = MechanismGenerator().generate(ctx, protein_family=family)
    else:
        ctx = None
        graph = None

    lit_summary = (
        get_evidence_summary(family, resolved.mutation.notation)
        if family
        else {
            "protein_family": "",
            "total_entries": 0,
            "by_grade": {},
            "has_direct_evidence": False,
            "has_quantitative_evidence": False,
        }
    )

    mutation_site = ctx.mutation_site if ctx else {}
    payload: dict = {
        "report_id": v2_report.report_id,
        "v2_report": v2_report.model_dump(mode="json"),
        "protein_identity": identity.to_dict(),
        "v3_context": (
            {
                "mutation_site": mutation_site,
                "structural_differences": ctx.structural_differences,
                "ligand_decomposition": ctx.ligand_decomposition,
                "neighborhood_4a": ctx.neighborhood_4a,
                "neighborhood_6a": ctx.neighborhood_6a,
                "qc_grade": ctx.qc_grade,
            }
            if ctx
            else {
                "note": "mutant structure not supplied — structural comparison "
                "was not computed and no structural changes are claimed."
            }
        ),
        "v3_causal_graph": graph.to_dict() if graph else None,
        "v3_literature": lit_summary,
        "evidence_localization": {
            "mutation_chain": resolved.mutation.chain or "",
            "mutation_residue_number": resolved.mutation.residue_number,
            "mutation_label": mutation_site.get("residue_label", ""),
            "ligand": resolved.ligand.identifier,
            "neighborhood_4a": [n.get("label", "") for n in ctx.neighborhood_4a] if ctx else [],
        },
    }
    payload = present_payload(payload)
    _V3_RESULTS[v2_report.report_id] = payload
    return payload


async def _store_upload(upload: UploadFile, upload_dir: Path) -> Path:
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in SUPPORTED_STRUCTURE_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="structure upload must be a .pdb, .cif, or .mmcif file",
        )
    upload_dir.mkdir(parents=True, exist_ok=True)
    destination = upload_dir / f"{uuid4().hex}{suffix}"
    size = 0
    try:
        with destination.open("wb") as handle:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail="structure upload exceeds the 25 MB limit",
                    )
                handle.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()
    return destination.resolve()


app = create_app()
