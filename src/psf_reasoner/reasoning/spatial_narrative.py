"""Organize a report into the contact neighborhood and wider context.

The split is explanatory, in the spirit of RipplePLM's direct-versus-distal
presentation. Sentences are built only from evidence already on the report.
"""

from __future__ import annotations

from psf_reasoner.schemas.evidence import EvidenceStatus, EvidenceType, PhysicalEvidence
from psf_reasoner.schemas.inputs import AnalysisRequest
from psf_reasoner.schemas.mechanisms import EffectScopeKind, StructuralMechanism
from psf_reasoner.schemas.report import SpatialNarrative

_LOCAL_TYPES = frozenset(
    {
        EvidenceType.ATOMIC_DISTANCE,
        EvidenceType.RESIDUE_CONTACT,
        EvidenceType.HYDROGEN_BOND,
        EvidenceType.SALT_BRIDGE,
        EvidenceType.HYDROPHOBIC_CONTACT,
        EvidenceType.PI_INTERACTION,
        EvidenceType.WATER_BRIDGE,
        EvidenceType.SOLVENT_EXPOSURE,
    }
)
_DISTAL_TYPES = frozenset(
    {
        EvidenceType.POCKET_GEOMETRY,
        EvidenceType.RESIDUE_NETWORK,
    }
)


def build_spatial_narrative(
    request: AnalysisRequest,
    evidence: tuple[PhysicalEvidence, ...],
    mechanisms: tuple[StructuralMechanism, ...],
) -> SpatialNarrative:
    ligand = request.ligand.identifier
    mutation = request.mutation.notation if request.mutation is not None else "the queried site"
    local = [_sentence(item) for item in evidence if _is_local(item)]
    distal = [_sentence(item) for item in evidence if item.evidence_type in _DISTAL_TYPES and _reported(item)]
    local.extend(_scope_lines(mechanisms, EffectScopeKind.DIRECT_CONTACT, "Direct contact-neighborhood"))
    distal.extend(_scope_lines(mechanisms, EffectScopeKind.DISTAL_INDIRECT, "Distal or indirect"))

    if not local:
        local.append(
            f"No computed contact, distance, or typed-interaction evidence was produced "
            f"for {mutation} and {ligand}."
        )
    if not distal:
        distal.append(
            "No pocket-geometry or residue-network evidence was produced. "
            "Wider structural context is therefore not described."
        )

    warnings = tuple(
        dict.fromkeys(
            mechanism.effect_scope.static_structure_warning
            for mechanism in mechanisms
            if mechanism.effect_scope is not None and mechanism.effect_scope.static_structure_warning
        )
    )
    return SpatialNarrative(
        local_contact=tuple(local),
        distal_context=tuple(distal),
        warnings=warnings,
    )


def _is_local(item: PhysicalEvidence) -> bool:
    if not _reported(item):
        return False
    if item.evidence_type in _LOCAL_TYPES:
        return True
    return item.evidence_type is EvidenceType.ENERGY_COMPONENT and item.external_predictor is None


def _reported(item: PhysicalEvidence) -> bool:
    return item.status in {EvidenceStatus.COMPUTED, EvidenceStatus.OBSERVED}


def _sentence(item: PhysicalEvidence) -> str:
    measurement = item.measurement
    if measurement is None or measurement.value is None:
        return f"{item.title} ({item.status.value})."
    unit = measurement.unit or ""
    suffix = ""
    if measurement.name == "local_interaction_score_delta":
        suffix = " This is a local interaction score, not a binding free energy."
    if item.external_predictor is not None:
        suffix = (
            f" External tool {item.external_predictor.tool_name}; sandboxed; "
            "not a PSF binding free energy."
        )
    return (
        f"{item.title}: {measurement.name}={measurement.value:g} {unit} "
        f"(direction={measurement.direction.value}, status={item.status.value}).{suffix}"
    )


def _scope_lines(
    mechanisms: tuple[StructuralMechanism, ...],
    scope: EffectScopeKind,
    label: str,
) -> list[str]:
    titles = [
        mechanism.title
        for mechanism in mechanisms
        if mechanism.effect_scope is not None and mechanism.effect_scope.scope is scope
    ]
    if not titles:
        return []
    return [f"{label} mechanisms: {', '.join(titles)}."]
