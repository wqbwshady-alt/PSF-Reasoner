"""Missing-evidence and validation-plan contracts."""

from enum import StrEnum

from pydantic import Field

from psf_reasoner.schemas.common import ScientificModel
from psf_reasoner.schemas.evidence import EvidenceType


class ValidationKind(StrEnum):
    STRUCTURE_ANALYSIS = "structure_analysis"
    MUTANT_MODELLING = "mutant_modelling"
    MOLECULAR_DYNAMICS = "molecular_dynamics"
    ENERGY_CALCULATION = "energy_calculation"
    BINDING_ASSAY = "binding_assay"
    FUNCTIONAL_ASSAY = "functional_assay"


class MissingEvidence(ScientificModel):
    id: str = Field(pattern=r"^missing-[a-f0-9]{12}$")
    evidence_type: EvidenceType
    reason: str = Field(min_length=1)
    impact: str = Field(min_length=1)
    related_claims: tuple[str, ...] = ()


class ValidationCriterion(ScientificModel):
    """Concrete, falsifiable content for one validation step.

    Inspired by Genie-CAT's emphasis on testable hypotheses: what to measure,
    on which structure or assay, and which observation would support or
    contradict the claim. Literature is attached only when this repository
    already holds a verified record for the same case.
    """

    measure: str = Field(min_length=1)
    system: str = Field(min_length=1)
    supports_if: str = Field(min_length=1)
    contradicts_if: str = Field(min_length=1)
    curated_context: str | None = None


class ValidationStep(ScientificModel):
    id: str = Field(pattern=r"^validation-[a-f0-9]{12}$")
    priority: int = Field(ge=1, le=5)
    kind: ValidationKind
    objective: str = Field(min_length=1)
    method: str = Field(min_length=1)
    expected_result: str = Field(min_length=1)
    addresses: tuple[str, ...] = ()
    criterion: ValidationCriterion | None = None


class ValidationRoadmap(ScientificModel):
    """Validation steps grouped by priority tier (V2 Phase 4C)."""

    priority_1: tuple[ValidationStep, ...] = ()
    priority_2: tuple[ValidationStep, ...] = ()
    priority_3: tuple[ValidationStep, ...] = ()
    priority_4: tuple[ValidationStep, ...] = ()
    priority_5: tuple[ValidationStep, ...] = ()


class ValidationPlan(ScientificModel):
    steps: tuple[ValidationStep, ...] = ()
    roadmap: ValidationRoadmap | None = None
