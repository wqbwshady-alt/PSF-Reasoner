"""Apply taxonomy, scope, validation criteria, and the spatial narrative.

Called from the application service after reasoning so baseline and LLM
engines share one evidence-gated pass. Claim identifiers are unchanged.
"""

from __future__ import annotations

from psf_reasoner.reasoning.affinity_guard import scrub_claim
from psf_reasoner.reasoning.effect_scope import tag_mechanism
from psf_reasoner.reasoning.resistance_taxonomy import (
    classify_for_mechanism,
    classify_resistance,
    is_resistance_phenotype,
)
from psf_reasoner.reasoning.spatial_narrative import build_spatial_narrative
from psf_reasoner.reasoning.validation_planner import attach_criterion
from psf_reasoner.schemas.evidence import PhysicalEvidence
from psf_reasoner.schemas.function import FunctionalHypothesis, FunctionType, ReverseCandidate
from psf_reasoner.schemas.inputs import AnalysisRequest
from psf_reasoner.schemas.mechanisms import StructuralMechanism
from psf_reasoner.schemas.report import SpatialNarrative
from psf_reasoner.schemas.validation import ValidationStep


def annotate_report_parts(
    request: AnalysisRequest,
    evidence: tuple[PhysicalEvidence, ...],
    mechanisms: tuple[StructuralMechanism, ...],
    hypotheses: tuple[FunctionalHypothesis, ...],
    candidates: tuple[ReverseCandidate, ...],
    steps: tuple[ValidationStep, ...],
) -> tuple[
    tuple[StructuralMechanism, ...],
    tuple[FunctionalHypothesis, ...],
    tuple[ReverseCandidate, ...],
    tuple[ValidationStep, ...],
    SpatialNarrative,
]:
    mechanisms = tuple(scrub_claim(tag_mechanism(item, evidence), evidence) for item in mechanisms)
    hypotheses = tuple(_annotate_hypothesis(item, request, evidence) for item in hypotheses)
    candidates = tuple(_annotate_candidate(item, request, evidence) for item in candidates)
    steps = tuple(attach_criterion(item, request) for item in steps)
    narrative = build_spatial_narrative(request, evidence, mechanisms)
    return mechanisms, hypotheses, candidates, steps, narrative


def _annotate_hypothesis(
    hypothesis: FunctionalHypothesis,
    request: AnalysisRequest,
    evidence: tuple[PhysicalEvidence, ...],
) -> FunctionalHypothesis:
    hypothesis = scrub_claim(hypothesis, evidence)
    if hypothesis.function_type is not FunctionType.DRUG_RESISTANCE:
        return hypothesis
    if hypothesis.resistance_classification is not None:
        return hypothesis
    return hypothesis.model_copy(
        update={"resistance_classification": classify_resistance(request, evidence)}
    )


def _annotate_candidate(
    candidate: ReverseCandidate,
    request: AnalysisRequest,
    evidence: tuple[PhysicalEvidence, ...],
) -> ReverseCandidate:
    candidate = scrub_claim(candidate, evidence)
    phenotype = request.phenotype.name if request.phenotype is not None else None
    if not is_resistance_phenotype(phenotype) or candidate.resistance_classification is not None:
        return candidate
    return candidate.model_copy(
        update={
            "resistance_classification": classify_for_mechanism(
                candidate.mechanism_type,
                request,
                evidence,
            )
        }
    )
