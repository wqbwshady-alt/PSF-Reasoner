"""Functional hypotheses and reverse candidates."""

from enum import StrEnum

from pydantic import Field

from psf_reasoner.schemas.common import Claim, Direction, ScientificModel
from psf_reasoner.schemas.mechanisms import MechanismType


class FunctionType(StrEnum):
    LIGAND_AFFINITY = "ligand_affinity"
    CATALYTIC_ACTIVITY = "catalytic_activity"
    PROTEIN_STABILITY = "protein_stability"
    DRUG_RESISTANCE = "drug_resistance"
    LIGAND_SELECTIVITY = "ligand_selectivity"
    ALLOSTERIC_REGULATION = "allosteric_regulation"


class SupportCoverage(ScientificModel):
    """Structured evidence coverage for functional hypotheses (V2 Phase 4A)."""

    current_evidence: tuple[str, ...] = ()
    missing_evidence: tuple[str, ...] = ()
    coverage_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_labels: tuple[str, ...] = ()  # human-readable names for current
    missing_labels: tuple[str, ...] = ()   # human-readable names for missing


class ResistanceMechanismClass(StrEnum):
    """Resistance-mechanism classes inspired by RESISTOR (OSPREY).

    RESISTOR separates mutations that weaken drug binding from mutations
    that strengthen endogenous-ligand binding. PSF adds an explicit
    conformational/stability class and an insufficient-evidence class so a
    label is not assigned without computed or observed support.
    """

    DECREASED_LIGAND_BINDING = "decreased_ligand_binding"
    INCREASED_SUBSTRATE_BINDING = "increased_substrate_binding"
    CONFORMATIONAL_OR_STABILITY = "conformational_or_stability"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class ResistanceClassification(ScientificModel):
    """Evidence-gated resistance class for one hypothesis or candidate.

    ``supporting_evidence_ids`` lists computed or observed evidence that
    justified the class. ``evidence_needed`` states what is still missing,
    including a paired substrate-bound structure when no endogenous-ligand
    comparison was supplied.
    """

    resistance_class: ResistanceMechanismClass
    basis: str = Field(min_length=1)
    supporting_evidence_ids: tuple[str, ...] = ()
    evidence_needed: tuple[str, ...] = ()
    also_supported: tuple[ResistanceMechanismClass, ...] = ()


class FunctionalHypothesis(Claim):
    function_type: FunctionType
    direction: Direction
    phenotype: str | None = None
    support_coverage: SupportCoverage | None = None
    resistance_classification: ResistanceClassification | None = None


class ReverseCandidate(Claim):
    mechanism_type: MechanismType
    expected_evidence: tuple[str, ...]
    rank: int
    resistance_classification: ResistanceClassification | None = None
