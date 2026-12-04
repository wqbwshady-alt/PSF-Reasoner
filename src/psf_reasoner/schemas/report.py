"""Complete PSF report contract."""

from datetime import UTC, datetime

from pydantic import Field

from psf_reasoner.schemas.common import CalibrationStatus, Confidence, ScientificModel
from psf_reasoner.schemas.consistency import ConsistencyCheck
from psf_reasoner.schemas.evidence import PhysicalEvidence
from psf_reasoner.schemas.function import FunctionalHypothesis, ReverseCandidate
from psf_reasoner.schemas.inputs import AnalysisMode, AnalysisRequest
from psf_reasoner.schemas.mechanisms import StructuralMechanism
from psf_reasoner.schemas.preparation import StructurePreparation, StructureQCReport
from psf_reasoner.schemas.validation import MissingEvidence, ValidationPlan


class SpatialNarrative(ScientificModel):
    """Human-readable split between the contact shell and wider context.

    This organizes an explanation. It is not a claim of improved predictive
    accuracy.
    """

    local_contact: tuple[str, ...] = ()
    distal_context: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class ExternalPredictorStatus(ScientificModel):
    """Whether a known external affinity tool was available on this run."""

    tool_name: str = Field(min_length=1)
    available: bool
    invoked: bool = False
    note: str = Field(min_length=1)


class PSFReport(ScientificModel):
    schema_version: str = "1.1.0"
    report_id: str = Field(pattern=r"^report-[a-f0-9]{12}$")
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    mode: AnalysisMode
    request: AnalysisRequest
    structure_preparation: tuple[StructurePreparation, ...] = ()
    structure_qc: StructureQCReport | None = None
    physical_evidence: tuple[PhysicalEvidence, ...] = ()
    structural_mechanisms: tuple[StructuralMechanism, ...] = ()
    functional_hypotheses: tuple[FunctionalHypothesis, ...] = ()
    reverse_candidates: tuple[ReverseCandidate, ...] = ()
    consistency_checks: tuple[ConsistencyCheck, ...] = ()
    missing_evidence: tuple[MissingEvidence, ...] = ()
    validation_plan: ValidationPlan = Field(default_factory=ValidationPlan)
    spatial_narrative: SpatialNarrative | None = None
    external_predictors: tuple[ExternalPredictorStatus, ...] = ()
    confidence: Confidence
    calibration_status: CalibrationStatus = CalibrationStatus.HEURISTIC
    overall_agreement_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="V2 Pathway Agreement Score — replaces confidence for report-level summary.",
    )
    limitations: tuple[str, ...] = ()
