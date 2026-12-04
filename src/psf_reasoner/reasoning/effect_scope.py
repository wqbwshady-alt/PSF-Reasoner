"""Tag mechanisms as direct contact effects or indirect/distal hypotheses.

Direct means the mutation site lies in the ligand contact neighborhood used
by the coordinate provider (default 4.0 Å). Indirect, network, and
conformational mechanisms inferred from a static structure carry an explicit
warning. The warning records a limit of the evidence; it does not invent a
binding free energy.
"""

from __future__ import annotations

from psf_reasoner.schemas.evidence import EvidenceStatus, EvidenceType, PhysicalEvidence
from psf_reasoner.schemas.mechanisms import (
    EffectScopeKind,
    EffectScopeTag,
    MechanismType,
    StructuralMechanism,
)

# Keep aligned with CoordinateEvidenceProvider's default cutoff.
CONTACT_NEIGHBORHOOD_ANGSTROM = 4.0

_DIRECT_TYPES = frozenset(
    {
        MechanismType.LIGAND_ANCHORING,
        MechanismType.POCKET_PACKING,
        MechanismType.WATER_NETWORK,
        MechanismType.POCKET_GEOMETRY,
    }
)

STATIC_STRUCTURE_WARNING = (
    "Indirect or distal effect inferred from a static structure. "
    "A single coordinate model, or a static wild-type/mutant pair, cannot establish "
    "conformational coupling, rearrangements outside the contact shell, or dynamic allostery. "
    "This remains a hypothesis until an ensemble, a mutant-state comparison aimed at that motion, "
    "or a dynamics run is available."
)


def tag_mechanism(
    mechanism: StructuralMechanism,
    evidence: tuple[PhysicalEvidence, ...],
) -> StructuralMechanism:
    if mechanism.effect_scope is not None:
        return mechanism
    return mechanism.model_copy(update={"effect_scope": effect_scope_for(mechanism.mechanism_type, evidence)})


def effect_scope_for(
    mechanism_type: MechanismType,
    evidence: tuple[PhysicalEvidence, ...],
) -> EffectScopeTag:
    in_contact, distance_note = _contact_neighborhood(evidence)
    ensemble = _has_dynamics_or_ensemble(evidence)
    warning = None if ensemble else STATIC_STRUCTURE_WARNING

    if mechanism_type in _DIRECT_TYPES:
        if in_contact is True:
            return EffectScopeTag(
                scope=EffectScopeKind.DIRECT_CONTACT,
                basis=(
                    f"{mechanism_type.value} is tagged as a direct contact-neighborhood effect. "
                    f"{distance_note}"
                ),
            )
        if in_contact is False:
            return EffectScopeTag(
                scope=EffectScopeKind.DISTAL_INDIRECT,
                basis=(
                    f"{mechanism_type.value} is tagged as indirect because the mutation site "
                    f"is outside the {CONTACT_NEIGHBORHOOD_ANGSTROM:g} Å ligand-contact neighborhood. "
                    f"{distance_note}"
                ),
                static_structure_warning=warning,
            )
        return EffectScopeTag(
            scope=EffectScopeKind.DIRECT_CONTACT,
            basis=(
                f"{mechanism_type.value} is proposed as a contact-neighborhood mechanism, "
                "but no coordinate distance to the ligand was computed, so the direct tag "
                "is not established by a measurement."
            ),
        )

    return EffectScopeTag(
        scope=EffectScopeKind.DISTAL_INDIRECT,
        basis=(
            f"{mechanism_type.value} is an indirect, distal, or conformational hypothesis "
            "rather than a change in the mutation site's own ligand contacts. "
            f"{distance_note or 'No ligand-distance measurement was attached.'}"
        ),
        static_structure_warning=warning,
    )


def _contact_neighborhood(
    evidence: tuple[PhysicalEvidence, ...],
) -> tuple[bool | None, str]:
    """Return True/False when a distance or contact was computed, else None."""
    saw_distance = False
    nearest: float | None = None
    for item in evidence:
        if item.status is not EvidenceStatus.COMPUTED or item.measurement is None:
            continue
        if item.evidence_type is EvidenceType.RESIDUE_CONTACT:
            return True, f"A computed residue–ligand contact is within {CONTACT_NEIGHBORHOOD_ANGSTROM:g} Å."
        name = item.measurement.name
        if name == "minimum_heavy_atom_distance" and item.measurement.value is not None:
            saw_distance = True
            value = item.measurement.value
            nearest = value if nearest is None else min(nearest, value)
        reference_contact = item.measurement.reference_value
        gained_contact = (item.measurement.value or 0) > 0
        if (
            name == "contact_state_delta"
            and reference_contact is not None
            and (reference_contact >= 1 or gained_contact)
        ):
            return True, "The paired contact-state comparison places the site in the ligand shell."
    if nearest is not None:
        inside = nearest <= CONTACT_NEIGHBORHOOD_ANGSTROM
        relation = "within" if inside else "outside"
        return inside, (
            f"Nearest computed heavy-atom distance to the ligand is {nearest:g} Å, "
            f"{relation} the {CONTACT_NEIGHBORHOOD_ANGSTROM:g} Å contact neighborhood."
        )
    if saw_distance:
        return None, ""
    return None, ""


def _has_dynamics_or_ensemble(evidence: tuple[PhysicalEvidence, ...]) -> bool:
    markers = ("molecular dynamics", "conformational ensemble", "trajectory")
    for item in evidence:
        if item.status not in {EvidenceStatus.COMPUTED, EvidenceStatus.OBSERVED}:
            continue
        methods = " ".join(entry.method or "" for entry in item.provenance)
        blob = f"{item.title} {item.description} {methods}".lower()
        if any(marker in blob for marker in markers):
            return True
    return False
