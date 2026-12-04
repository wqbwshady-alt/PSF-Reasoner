"""Evidence-gated resistance-mechanism classes.

The split between weaker drug binding and stronger endogenous-ligand binding
follows RESISTOR in OSPREY (Guerin et al., Cell Systems 2022,
doi:10.1016/j.cels.2022.09.003). A class is assigned only from computed or
observed evidence. Inferred residue-property priors and required predictions
do not qualify. No endogenous-ligand comparison is invented when the request
does not supply one.
"""

from __future__ import annotations

from psf_reasoner.schemas.common import Direction
from psf_reasoner.schemas.evidence import EvidenceStatus, PhysicalEvidence
from psf_reasoner.schemas.function import ResistanceClassification, ResistanceMechanismClass
from psf_reasoner.schemas.inputs import AnalysisRequest
from psf_reasoner.schemas.mechanisms import MechanismType

_USABLE = frozenset({EvidenceStatus.COMPUTED, EvidenceStatus.OBSERVED})

# Measurement name -> direction that means the named ligand interaction weakened.
_LIGAND_WEAKENING: dict[str, Direction] = {
    "contact_state_delta": Direction.DECREASE,
    "nearest_heavy_atom_distance_delta": Direction.INCREASE,
    "typed_hydrophobic_contact_count_delta": Direction.DECREASE,
    "typed_hydrogen_bond_count_delta": Direction.DECREASE,
    "typed_salt_bridge_count_delta": Direction.DECREASE,
    "typed_pi_interaction_count_delta": Direction.DECREASE,
    "water_bridge_count_delta": Direction.DECREASE,
    "local_interaction_score_delta": Direction.INCREASE,
    "qualitative_resistance_affinity_label": Direction.INCREASE,
}

# Measurement name -> direction that means a named partner binds more tightly.
_TIGHTER_BINDING: dict[str, Direction] = {
    "contact_state_delta": Direction.INCREASE,
    "nearest_heavy_atom_distance_delta": Direction.DECREASE,
    "typed_hydrophobic_contact_count_delta": Direction.INCREASE,
    "typed_hydrogen_bond_count_delta": Direction.INCREASE,
    "typed_salt_bridge_count_delta": Direction.INCREASE,
    "typed_pi_interaction_count_delta": Direction.INCREASE,
    "water_bridge_count_delta": Direction.INCREASE,
    "local_interaction_score_delta": Direction.DECREASE,
}

_CONFORMATIONAL_MEASUREMENTS = frozenset(
    {
        "residue_sasa_delta",
        "ligand_shell_bounding_box_volume_delta",
        "pocket_residue_count_delta",
        "mutation_site_network_degree_delta",
    }
)

_BINDING_MECHANISMS = frozenset(
    {
        MechanismType.POCKET_PACKING,
        MechanismType.LIGAND_ANCHORING,
        MechanismType.WATER_NETWORK,
    }
)

_CONFORMATIONAL_MECHANISMS = frozenset(
    {
        MechanismType.CONFORMATIONAL_PREFERENCE,
        MechanismType.LOCAL_STABILITY,
        MechanismType.POCKET_FLEXIBILITY,
        MechanismType.ALLOSTERIC_PATH,
        MechanismType.RESIDUE_NETWORK,
        MechanismType.POCKET_GEOMETRY,
    }
)

NEED_LIGAND = (
    "Paired wild-type and mutant structures of the same drug or ligand complex, "
    "or a computed contact, distance, or interaction comparison showing whether "
    "ligand binding weakened."
)
NEED_SUBSTRATE = (
    "A paired substrate-bound or endogenous-ligand structure for the same mutation. "
    "None was supplied, so increased endogenous/substrate binding is not classified."
)
NEED_SUBSTRATE_UNMEASURED = (
    "A substrate or endogenous ligand was named, but no computed or observed "
    "comparison of that partner's binding was produced. Increased substrate "
    "binding is not classified."
)
NEED_CONFORMATION = (
    "A computed stability or conformational comparison (residue SASA, pocket "
    "geometry, residue-network delta, or an ensemble) on the supplied structures."
)


def is_resistance_phenotype(name: str | None) -> bool:
    if not name:
        return False
    return name == "drug_resistance" or name.endswith("_resistance") or "resistance" in name


def classify_resistance(
    request: AnalysisRequest,
    evidence: tuple[PhysicalEvidence, ...],
) -> ResistanceClassification:
    """Choose one class for a resistance hypothesis from usable evidence."""
    ligand_ids = _ligand_weakening_ids(evidence)
    substrate_ids = _substrate_strengthening_ids(request, evidence)
    conform_ids = _conformational_ids(evidence)
    gaps = _gaps(request, ligand_ids, substrate_ids, conform_ids)

    if substrate_ids and not ligand_ids:
        return _make(
            ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING,
            substrate_ids,
            evidence,
            gaps,
            (
                "Computed or observed evidence supports stronger binding of the "
                "supplied substrate or endogenous ligand. This is not a PSF binding free energy."
            ),
        )
    if ligand_ids:
        also: list[ResistanceMechanismClass] = []
        if substrate_ids:
            also.append(ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING)
        if conform_ids:
            also.append(ResistanceMechanismClass.CONFORMATIONAL_OR_STABILITY)
        return _make(
            ResistanceMechanismClass.DECREASED_LIGAND_BINDING,
            ligand_ids,
            evidence,
            gaps,
            (
                "Computed or observed evidence supports weaker binding of the queried ligand. "
                "External predictor values, if cited, stay sandboxed and are not a PSF ΔΔG."
            ),
            also=tuple(also),
        )
    if conform_ids:
        return _make(
            ResistanceMechanismClass.CONFORMATIONAL_OR_STABILITY,
            conform_ids,
            evidence,
            gaps,
            (
                "Computed or observed geometry, exposure, or pocket-network evidence "
                "supports a conformational or stability change. Ligand-contact loss "
                "and a substrate comparison were not both established."
            ),
        )
    return ResistanceClassification(
        resistance_class=ResistanceMechanismClass.INSUFFICIENT_EVIDENCE,
        basis=(
            "No computed or observed evidence supports decreased ligand binding, "
            "increased substrate binding, or a conformational/stability change. "
            "Inferred priors and required predictions were not used as support."
        ),
        evidence_needed=gaps,
    )


def classify_for_mechanism(
    mechanism_type: MechanismType,
    request: AnalysisRequest,
    evidence: tuple[PhysicalEvidence, ...],
) -> ResistanceClassification:
    """Class for one reverse candidate, limited to what that mechanism claims."""
    ligand_ids = _ligand_weakening_ids(evidence)
    substrate_ids = _substrate_strengthening_ids(request, evidence)
    conform_ids = _conformational_ids(evidence)
    gaps = _gaps(request, ligand_ids, substrate_ids, conform_ids)

    if mechanism_type in _BINDING_MECHANISMS:
        if ligand_ids:
            also = (
                (ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING,)
                if substrate_ids
                else ()
            )
            return _make(
                ResistanceMechanismClass.DECREASED_LIGAND_BINDING,
                ligand_ids,
                evidence,
                gaps,
                (
                    f"The {mechanism_type.value} candidate is classified as decreased "
                    "ligand binding because computed or observed ligand-contact evidence supports it."
                ),
                also=also,
            )
        return ResistanceClassification(
            resistance_class=ResistanceMechanismClass.INSUFFICIENT_EVIDENCE,
            basis=(
                f"The {mechanism_type.value} candidate would require computed or observed "
                "evidence that the queried ligand binds more weakly. That evidence is absent, "
                "so the class stays insufficient."
            ),
            evidence_needed=gaps,
        )

    if mechanism_type in _CONFORMATIONAL_MECHANISMS:
        if conform_ids:
            return _make(
                ResistanceMechanismClass.CONFORMATIONAL_OR_STABILITY,
                conform_ids,
                evidence,
                gaps,
                (
                    f"The {mechanism_type.value} candidate is classified as a conformational "
                    "or stability change from computed or observed geometry, exposure, or network evidence."
                ),
            )
        return ResistanceClassification(
            resistance_class=ResistanceMechanismClass.INSUFFICIENT_EVIDENCE,
            basis=(
                f"The {mechanism_type.value} candidate is not assigned a conformational class "
                "without a computed or observed geometry, exposure, or network comparison."
            ),
            evidence_needed=gaps,
        )

    return ResistanceClassification(
        resistance_class=ResistanceMechanismClass.INSUFFICIENT_EVIDENCE,
        basis=f"No resistance rule is defined for mechanism type {mechanism_type.value}.",
        evidence_needed=gaps,
    )


def _gaps(
    request: AnalysisRequest,
    ligand_ids: tuple[str, ...],
    substrate_ids: tuple[str, ...],
    conform_ids: tuple[str, ...],
) -> tuple[str, ...]:
    needed: list[str] = []
    if not ligand_ids:
        needed.append(NEED_LIGAND)
    if not substrate_ids:
        named = request.substrate_structure is not None or request.endogenous_ligand is not None
        needed.append(NEED_SUBSTRATE_UNMEASURED if named else NEED_SUBSTRATE)
    if not conform_ids:
        needed.append(NEED_CONFORMATION)
    return tuple(needed)


def _make(
    resistance_class: ResistanceMechanismClass,
    evidence_ids: tuple[str, ...],
    evidence: tuple[PhysicalEvidence, ...],
    gaps: tuple[str, ...],
    lead: str,
    *,
    also: tuple[ResistanceMechanismClass, ...] = (),
) -> ResistanceClassification:
    by_id = {item.id: item for item in evidence}
    details = "; ".join(_describe(by_id[item_id]) for item_id in evidence_ids if item_id in by_id)
    return ResistanceClassification(
        resistance_class=resistance_class,
        basis=f"{lead} Supporting evidence: {details}.",
        supporting_evidence_ids=evidence_ids,
        evidence_needed=gaps,
        also_supported=also,
    )


def _describe(item: PhysicalEvidence) -> str:
    measurement = item.measurement
    if measurement is None or measurement.value is None:
        text = item.title
    else:
        unit = measurement.unit or ""
        text = (
            f"{item.title} ({measurement.name}={measurement.value:g} {unit}, "
            f"direction={measurement.direction.value}, status={item.status.value})"
        )
    if item.external_predictor is not None:
        text += (
            f" [external tool {item.external_predictor.tool_name}; "
            "sandboxed; not a PSF binding free energy]"
        )
    return text


def _ligand_weakening_ids(evidence: tuple[PhysicalEvidence, ...]) -> tuple[str, ...]:
    found: list[str] = []
    for item in evidence:
        if item.status not in _USABLE or _is_substrate_item(item):
            continue
        if item.external_predictor is not None:
            if item.measurement is not None and item.measurement.direction is Direction.DECREASE:
                found.append(item.id)
            continue
        if item.measurement is None:
            continue
        expected = _LIGAND_WEAKENING.get(item.measurement.name)
        if expected is not None and item.measurement.direction is expected:
            found.append(item.id)
    return tuple(found)


def _substrate_strengthening_ids(
    request: AnalysisRequest,
    evidence: tuple[PhysicalEvidence, ...],
) -> tuple[str, ...]:
    found: list[str] = []
    for item in evidence:
        if item.status not in _USABLE or not _is_substrate_item(item, request):
            continue
        if item.measurement is None:
            continue
        expected = _TIGHTER_BINDING.get(item.measurement.name)
        if expected is not None and item.measurement.direction is expected:
            found.append(item.id)
    return tuple(found)


def _conformational_ids(evidence: tuple[PhysicalEvidence, ...]) -> tuple[str, ...]:
    found: list[str] = []
    for item in evidence:
        if item.status not in _USABLE or item.measurement is None:
            continue
        if item.measurement.name not in _CONFORMATIONAL_MEASUREMENTS:
            continue
        if item.measurement.direction in {Direction.UNCHANGED, Direction.UNKNOWN}:
            continue
        found.append(item.id)
    return tuple(found)


def _is_substrate_item(item: PhysicalEvidence, request: AnalysisRequest | None = None) -> bool:
    endogenous = ""
    if request is not None and request.endogenous_ligand is not None:
        endogenous = request.endogenous_ligand.identifier.lower()
    blob = " ".join((item.title, item.description, *item.entities)).lower()
    if endogenous and endogenous in blob:
        return True
    return "substrate" in blob or "endogenous" in blob
