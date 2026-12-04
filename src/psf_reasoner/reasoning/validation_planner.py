"""Attach a concrete, falsifiable criterion to each validation step.

The step's existing objective, method, and expected result stay in place.
The criterion adds what to measure, on which structure or assay, and which
observation would support or contradict the hypothesis. The only literature
sentence is the repository's already-verified V82A/MK1 label.
"""

from __future__ import annotations

from psf_reasoner.schemas.inputs import AnalysisRequest
from psf_reasoner.schemas.validation import ValidationCriterion, ValidationKind, ValidationStep

_V82A_MK1_CONTEXT = (
    "Already in this repository and still verified: Mahalingam et al., Eur J Biochem 2004 "
    "(PMID 15066177, DOI 10.1111/j.1432-1033.2004.04060.x) report that the Ki of PR(V82A) "
    "was 3.3-fold that of wild type against indinavir. Absolute Ki values are not stored. "
    "This label is context for the example, not a PSF prediction and not a calibrated ΔΔG."
)


def attach_criterion(step: ValidationStep, request: AnalysisRequest) -> ValidationStep:
    if step.criterion is not None:
        return step
    return step.model_copy(update={"criterion": criterion_for(step, request)})


def criterion_for(step: ValidationStep, request: AnalysisRequest) -> ValidationCriterion:
    ligand = request.ligand.identifier
    mutation = request.mutation.notation if request.mutation is not None else "the variant"
    system = _structure_system(request)
    curated = _curated_context(request) if step.kind is ValidationKind.BINDING_ASSAY else None
    objective = step.objective.lower()

    if step.kind is ValidationKind.MUTANT_MODELLING and "discriminate" in objective:
        return ValidationCriterion(
            measure=(
                f"Contact state, ligand-shell geometry proxy, and water-bridge count "
                f"for {mutation} with {ligand}."
            ),
            system=system,
            supports_if=(
                "One candidate-specific signature changes while the others do not: "
                "contact loss for packing, a typed interaction loss for anchoring, "
                "or a water-bridge change for the hydration candidate."
            ),
            contradicts_if=(
                "Contact state, shell geometry, and water-bridge count are all unchanged "
                "between the paired structures, so the candidates stay undistinguished."
            ),
        )
    if step.kind is ValidationKind.MUTANT_MODELLING:
        return ValidationCriterion(
            measure=(
                f"Nearest heavy-atom distance and residue–ligand contact state "
                f"for {mutation} against {ligand}."
            ),
            system=system,
            supports_if=(
                "The mutant loses the reference contact or the nearest heavy-atom distance "
                "increases in the same ligand complex."
            ),
            contradicts_if=(
                "Contact state and nearest heavy-atom distance are unchanged between the "
                "reference and mutant structures."
            ),
        )
    if step.kind is ValidationKind.STRUCTURE_ANALYSIS:
        return ValidationCriterion(
            measure=f"Ligand-shell geometry proxy and residue SASA at {mutation}.",
            system=system,
            supports_if=(
                "Shell volume or residue SASA changes in the direction predicted by the "
                "packing or conformational hypothesis."
            ),
            contradicts_if="Shell geometry and residue SASA are unchanged on the paired structures.",
        )
    if step.kind is ValidationKind.BINDING_ASSAY:
        return ValidationCriterion(
            measure=(
                f"Matched binding readout for {ligand} on wild-type and {mutation} protein. "
                "The assay defines whether that readout is Ki, Kd, or IC50. This plan does not "
                "supply a number."
            ),
            system=(
                f"Purified wild-type and {mutation} protein, same {ligand} preparation, "
                "same buffer and temperature."
            ),
            supports_if=(
                f"Mutant affinity for {ligand} is weaker than wild type under those matched conditions."
            ),
            contradicts_if=f"Mutant affinity for {ligand} is unchanged or tighter than wild type.",
            curated_context=curated,
        )
    if step.kind is ValidationKind.MOLECULAR_DYNAMICS:
        return ValidationCriterion(
            measure=(
                f"Contact occupancy, residue RMSF, and hydrogen-bond lifetime at {mutation} "
                f"for ligand {ligand}."
            ),
            system=(
                f"Matched wild-type and {mutation} simulations started from the supplied "
                f"{ligand} complex, with at least two independent replicates."
            ),
            supports_if=(
                "Favorable ligand-contact occupancy drops in the mutant and stays lower "
                "across replicates."
            ),
            contradicts_if="Contact occupancies match the wild type within replicate variation.",
        )
    if step.kind is ValidationKind.ENERGY_CALCULATION:
        return ValidationCriterion(
            measure=(
                f"An external energy or affinity-method score for {mutation} with {ligand}, "
                "reported under that method's own name and unit."
            ),
            system=system,
            supports_if=(
                "The external method reports weaker ligand binding and its limitations are recorded. "
                "The number remains sandboxed evidence, not a PSF binding free energy."
            ),
            contradicts_if=(
                "The external method reports unchanged or tighter binding, or it cannot be run "
                "on the supplied structures."
            ),
        )
    return ValidationCriterion(
        measure=(
            f"Catalytic competence and inhibitor susceptibility of wild-type versus {mutation}, "
            f"read out with {ligand}."
        ),
        system=(
            f"Matched enzyme assay for activity, plus a susceptibility assay using {ligand}, "
            "in the same genetic background."
        ),
        supports_if=(
            "Activity is retained while susceptibility to the inhibitor decreases. "
            "A fold-change is an assay result, not a value computed by PSF."
        ),
        contradicts_if=(
            "Activity is lost, which would favor a fitness defect, or susceptibility "
            "to the inhibitor is unchanged."
        ),
    )


def _structure_system(request: AnalysisRequest) -> str:
    reference = request.structure.path or request.structure.upload_id or "the supplied reference structure"
    ligand = request.ligand.identifier
    if request.mutant_structure is not None:
        mutant = (
            request.mutant_structure.path
            or request.mutant_structure.upload_id
            or "the supplied mutant structure"
        )
        return f"Paired structures: reference {reference}; mutant {mutant}; ligand {ligand}."
    return (
        f"Reference structure {reference} with ligand {request.ligand.identifier}. "
        "A mutant structure was not supplied, so the comparison still has to be built "
        "or measured before this step can discriminate the hypothesis."
    )


def _curated_context(request: AnalysisRequest) -> str | None:
    if request.mutation is None:
        return None
    if request.mutation.notation == "V82A" and request.ligand.identifier.upper() == "MK1":
        return _V82A_MK1_CONTEXT
    return None
