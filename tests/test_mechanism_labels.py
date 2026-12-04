"""Evidence-gated resistance classes, direct/distal tags, and sandboxed predictors."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from psf_reasoner.bootstrap import create_default_service
from psf_reasoner.identifiers import make_id
from psf_reasoner.physical.coordinates import DEFAULT_CONTACT_CUTOFF_ANGSTROM
from psf_reasoner.physical.external_predictors import (
    ExternalPredictorEvidenceProvider,
    parse_foldx_output,
    probe_external_predictors,
)
from psf_reasoner.reasoning.affinity_guard import scrub_invented_binding_energies
from psf_reasoner.reasoning.annotate import annotate_report_parts
from psf_reasoner.reasoning.effect_scope import (
    CONTACT_NEIGHBORHOOD_ANGSTROM,
    STATIC_STRUCTURE_WARNING,
    effect_scope_for,
)
from psf_reasoner.reasoning.resistance_taxonomy import (
    NEED_SUBSTRATE,
    classify_for_mechanism,
    classify_resistance,
)
from psf_reasoner.reasoning.validation_planner import criterion_for
from psf_reasoner.schemas.common import CalibrationStatus, Direction
from psf_reasoner.schemas.evidence import (
    EvidenceStatus,
    EvidenceType,
    ExternalPredictorRecord,
    Measurement,
    PhysicalEvidence,
)
from psf_reasoner.schemas.function import (
    FunctionalHypothesis,
    FunctionType,
    ResistanceMechanismClass,
)
from psf_reasoner.schemas.inputs import (
    AnalysisRequest,
    LigandSpec,
    MutationSpec,
    PhenotypeSpec,
    StructureInput,
    SuppliedExternalPrediction,
)
from psf_reasoner.schemas.mechanisms import EffectScopeKind, MechanismType, StructuralMechanism
from psf_reasoner.schemas.validation import ValidationKind, ValidationStep

ROOT = Path(__file__).resolve().parents[1]
WT = ROOT / "examples" / "data" / "1sdt.cif"
MUT = ROOT / "examples" / "data" / "1sdv.cif"


def _request(**overrides) -> AnalysisRequest:
    payload = {
        "structure": StructureInput(path="wt.pdb"),
        "ligand": LigandSpec(identifier="MK1"),
        "mutation": MutationSpec(notation="V82A"),
        "phenotype": PhenotypeSpec(name="drug_resistance"),
    }
    payload.update(overrides)
    return AnalysisRequest(**payload)


def _evidence(
    name: str,
    direction: Direction,
    *,
    status: EvidenceStatus = EvidenceStatus.COMPUTED,
    evidence_type: EvidenceType = EvidenceType.RESIDUE_CONTACT,
    title: str | None = None,
    description: str | None = None,
    entities: tuple[str, ...] = (),
    external: ExternalPredictorRecord | None = None,
    value: float = 1.0,
) -> PhysicalEvidence:
    return PhysicalEvidence(
        id=make_id("evidence", name, direction.value, status.value, title or name),
        title=title or name,
        description=description or name,
        evidence_type=evidence_type,
        status=status,
        entities=entities,
        measurement=Measurement(name=name, value=value, unit="test", direction=direction),
        confidence=0.5,
        external_predictor=external,
    )


def _mechanism(mechanism_type: MechanismType) -> StructuralMechanism:
    return StructuralMechanism(
        id=make_id("mechanism", mechanism_type.value),
        title=mechanism_type.value,
        description="Candidate mechanism for the scope tag.",
        mechanism_type=mechanism_type,
        confidence=0.4,
    )


def test_contact_neighborhood_matches_coordinate_cutoff() -> None:
    assert CONTACT_NEIGHBORHOOD_ANGSTROM == DEFAULT_CONTACT_CUTOFF_ANGSTROM


def test_inferred_or_required_evidence_is_not_enough_for_a_class() -> None:
    evidence = (
        _evidence(
            "side_chain_size_class_delta",
            Direction.DECREASE,
            status=EvidenceStatus.INFERRED,
            evidence_type=EvidenceType.RESIDUE_PROPERTY_CHANGE,
        ),
        _evidence(
            "contact_state_delta",
            Direction.DECREASE,
            status=EvidenceStatus.REQUIRED,
        ),
    )
    result = classify_resistance(_request(), evidence)
    assert result.resistance_class is ResistanceMechanismClass.INSUFFICIENT_EVIDENCE
    assert result.supporting_evidence_ids == ()
    assert any("substrate-bound" in line for line in result.evidence_needed)
    assert NEED_SUBSTRATE in result.evidence_needed


def test_contact_loss_assigns_decreased_ligand_binding() -> None:
    evidence = (_evidence("contact_state_delta", Direction.DECREASE),)
    result = classify_resistance(_request(), evidence)
    assert result.resistance_class is ResistanceMechanismClass.DECREASED_LIGAND_BINDING
    assert result.supporting_evidence_ids == (evidence[0].id,)
    assert result.resistance_class is not ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING
    assert any("substrate" in line for line in result.evidence_needed)


def test_substrate_class_requires_a_supplied_partner_comparison() -> None:
    unlabeled = (
        _evidence("contact_state_delta", Direction.INCREASE, title="Contact gained"),
    )
    assert (
        classify_resistance(_request(), unlabeled).resistance_class
        is not ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING
    )

    substrate = (
        _evidence(
            "contact_state_delta",
            Direction.INCREASE,
            title="Endogenous substrate contact comparison",
            description="Paired endogenous substrate complex shows a gained contact.",
            entities=("substrate",),
        ),
    )
    result = classify_resistance(_request(), substrate)
    assert result.resistance_class is ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING
    assert result.supporting_evidence_ids == (substrate[0].id,)


def test_named_substrate_without_a_measurement_stays_insufficient() -> None:
    request = _request(endogenous_ligand=LigandSpec(identifier="SUB"))
    result = classify_resistance(request, ())
    assert result.resistance_class is ResistanceMechanismClass.INSUFFICIENT_EVIDENCE
    assert any("was named" in line for line in result.evidence_needed)


def test_geometry_change_without_contact_loss_is_conformational() -> None:
    evidence = (
        _evidence(
            "residue_sasa_delta",
            Direction.INCREASE,
            evidence_type=EvidenceType.SOLVENT_EXPOSURE,
        ),
    )
    result = classify_resistance(_request(), evidence)
    assert result.resistance_class is ResistanceMechanismClass.CONFORMATIONAL_OR_STABILITY


def test_reverse_candidate_class_follows_its_mechanism() -> None:
    contact = _evidence("contact_state_delta", Direction.DECREASE)
    packing = classify_for_mechanism(MechanismType.POCKET_PACKING, _request(), (contact,))
    network = classify_for_mechanism(MechanismType.RESIDUE_NETWORK, _request(), (contact,))
    assert packing.resistance_class is ResistanceMechanismClass.DECREASED_LIGAND_BINDING
    assert network.resistance_class is ResistanceMechanismClass.INSUFFICIENT_EVIDENCE


def test_direct_tag_uses_the_contact_neighborhood() -> None:
    near = _evidence(
        "minimum_heavy_atom_distance",
        Direction.UNKNOWN,
        evidence_type=EvidenceType.ATOMIC_DISTANCE,
        value=3.2,
    )
    far = _evidence(
        "minimum_heavy_atom_distance",
        Direction.UNKNOWN,
        evidence_type=EvidenceType.ATOMIC_DISTANCE,
        value=8.5,
    )
    direct = effect_scope_for(MechanismType.POCKET_PACKING, (near,))
    indirect = effect_scope_for(MechanismType.POCKET_PACKING, (far,))
    network = effect_scope_for(MechanismType.RESIDUE_NETWORK, (near,))
    assert direct.scope is EffectScopeKind.DIRECT_CONTACT
    assert direct.static_structure_warning is None
    assert indirect.scope is EffectScopeKind.DISTAL_INDIRECT
    assert indirect.static_structure_warning == STATIC_STRUCTURE_WARNING
    assert network.scope is EffectScopeKind.DISTAL_INDIRECT
    assert network.static_structure_warning == STATIC_STRUCTURE_WARNING


def test_scrub_removes_invented_binding_free_energy_and_keeps_evidence_values() -> None:
    invented = scrub_invented_binding_energies("Model proposes ΔΔG = 4.2 kcal/mol.", set())
    assert "4.2" not in invented
    assert "kcal/mol" not in invented
    kept = scrub_invented_binding_energies("External file reports 1.8 kcal/mol.", {1.8})
    assert "1.8 kcal/mol" in kept


def test_external_record_cannot_be_relabeled_as_psf_energy() -> None:
    with pytest.raises(ValidationError):
        ExternalPredictorRecord(
            tool_name="foldx",
            method="BuildModel",
            counts_as_psf_binding_free_energy=True,
        )


def test_uninstalled_predictors_are_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/nonexistent")
    monkeypatch.delenv("PSF_FOLDX_PATH", raising=False)
    monkeypatch.delenv("PSF_ROSETTA_PATH", raising=False)
    monkeypatch.delenv("PSF_FOLDX", raising=False)
    request = _request()
    assert ExternalPredictorEvidenceProvider().collect(request) == ()
    statuses = {item.tool_name: item for item in probe_external_predictors(request)}
    assert statuses["foldx"].available is False
    assert statuses["foldx"].invoked is False
    assert "not installed" in statuses["foldx"].note
    assert statuses["prempli"].invoked is False
    assert "not bundled" in statuses["prempli"].note


def test_supplied_prediction_is_sandboxed_evidence() -> None:
    request = _request(
        external_predictions=(
            SuppliedExternalPrediction(
                tool_name="foldx",
                method="FoldX BuildModel energy difference on the supplied complex",
                result_value=1.4,
                result_unit="kcal/mol",
                direction=Direction.DECREASE,
                limitations=("FoldX was not cross-checked against an assay.",),
            ),
        )
    )
    evidence = ExternalPredictorEvidenceProvider().collect(request)
    assert len(evidence) == 1
    record = evidence[0].external_predictor
    assert record is not None
    assert record.sandboxed is True
    assert record.counts_as_psf_binding_free_energy is False
    assert evidence[0].calibration_status is CalibrationStatus.HEURISTIC
    assert "not a PSF-Reasoner binding free energy" in evidence[0].description
    classified = classify_resistance(request, evidence)
    assert classified.resistance_class is ResistanceMechanismClass.DECREASED_LIGAND_BINDING
    assert "not a PSF binding free energy" in classified.basis


def test_unknown_direction_external_score_does_not_assign_a_class() -> None:
    evidence = (
        _evidence(
            "external_foldx_score",
            Direction.UNKNOWN,
            evidence_type=EvidenceType.ENERGY_COMPONENT,
            external=ExternalPredictorRecord(tool_name="foldx", method="imported file"),
            value=1.4,
        ),
    )
    result = classify_resistance(_request(), evidence)
    assert result.resistance_class is ResistanceMechanismClass.INSUFFICIENT_EVIDENCE


def test_foldx_output_parser_skips_ambiguous_files(tmp_path: Path) -> None:
    explicit = tmp_path / "foldx.txt"
    explicit.write_text("1.25 kcal/mol decrease\n", encoding="utf-8")
    assert parse_foldx_output(explicit) == (1.25, "kcal/mol", Direction.DECREASE)
    ambiguous = tmp_path / "table.txt"
    ambiguous.write_text("header\n1.0\n2.0\n", encoding="utf-8")
    assert parse_foldx_output(ambiguous) is None
    payload = tmp_path / "foldx.json"
    payload.write_text(
        json.dumps({"value": 0.4, "unit": "kcal/mol", "direction": "increase"}),
        encoding="utf-8",
    )
    assert parse_foldx_output(payload) == (0.4, "kcal/mol", Direction.INCREASE)


def test_validation_criterion_is_concrete_and_cites_only_the_verified_case() -> None:
    step = ValidationStep(
        id=make_id("validation", "affinity"),
        priority=3,
        kind=ValidationKind.BINDING_ASSAY,
        objective="Determine whether inhibitor affinity decreases.",
        method="Matched binding assay.",
        expected_result="A weaker mutant readout would support the hypothesis.",
    )
    v82a = criterion_for(step, _request())
    assert v82a.measure and v82a.system and v82a.supports_if and v82a.contradicts_if
    assert v82a.curated_context is not None
    assert "15066177" in v82a.curated_context
    assert "3.3-fold" in v82a.curated_context
    other = criterion_for(
        step,
        _request(mutation=MutationSpec(notation="L90M"), ligand=LigandSpec(identifier="SQV")),
    )
    assert other.curated_context is None


def test_annotation_scrubs_invented_energy_without_changing_ids() -> None:
    hypothesis = FunctionalHypothesis(
        id=make_id("hypothesis", "drug_resistance"),
        title="Resistance",
        description="The mutation causes ΔΔG = 9.9 kcal/mol of resistance.",
        function_type=FunctionType.DRUG_RESISTANCE,
        direction=Direction.INCREASE,
        confidence=0.2,
    )
    _, hypotheses, _, steps, narrative = annotate_report_parts(
        _request(),
        (),
        (_mechanism(MechanismType.POCKET_PACKING),),
        (hypothesis,),
        (),
        (
            ValidationStep(
                id=make_id("validation", "contacts"),
                priority=1,
                kind=ValidationKind.MUTANT_MODELLING,
                objective="Test contacts.",
                method="Compare structures.",
                expected_result="A contact change would support the mechanism.",
            ),
        ),
    )
    assert hypotheses[0].id == hypothesis.id
    assert "9.9" not in hypotheses[0].description
    assert hypotheses[0].resistance_classification is not None
    assert hypotheses[0].resistance_classification.resistance_class is (
        ResistanceMechanismClass.INSUFFICIENT_EVIDENCE
    )
    assert steps[0].criterion is not None
    assert narrative.local_contact and narrative.distal_context


def test_v82a_analyze_exposes_the_new_report_fields() -> None:
    report = create_default_service().analyze(
        AnalysisRequest(
            structure=StructureInput(path=str(WT)),
            mutant_structure=StructureInput(path=str(MUT)),
            ligand=LigandSpec(identifier="MK1"),
            mutation=MutationSpec(notation="V82A", chain="A"),
            phenotype=PhenotypeSpec(name="drug_resistance"),
        )
    )
    assert report.schema_version == "1.1.0"
    assert report.calibration_status is CalibrationStatus.HEURISTIC
    resistance = next(
        item for item in report.functional_hypotheses if item.function_type is FunctionType.DRUG_RESISTANCE
    )
    classification = resistance.resistance_classification
    assert classification is not None
    assert classification.resistance_class is ResistanceMechanismClass.DECREASED_LIGAND_BINDING
    assert classification.resistance_class is not ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING
    assert classification.supporting_evidence_ids
    known = {item.id: item for item in report.physical_evidence}
    for evidence_id in classification.supporting_evidence_ids:
        assert known[evidence_id].status in {EvidenceStatus.COMPUTED, EvidenceStatus.OBSERVED}
    assert all(
        item.resistance_classification is not None
        and item.resistance_classification.resistance_class
        is not ResistanceMechanismClass.INCREASED_SUBSTRATE_BINDING
        for item in report.reverse_candidates
    )
    assert any(item.effect_scope is not None for item in report.structural_mechanisms)
    assert any(
        item.effect_scope is not None and item.effect_scope.scope is EffectScopeKind.DIRECT_CONTACT
        for item in report.structural_mechanisms
    )
    distal = [
        item
        for item in report.structural_mechanisms
        if item.effect_scope is not None and item.effect_scope.scope is EffectScopeKind.DISTAL_INDIRECT
    ]
    if distal:
        assert report.spatial_narrative is not None
        assert STATIC_STRUCTURE_WARNING in report.spatial_narrative.warnings
    assert report.spatial_narrative is not None
    assert report.spatial_narrative.local_contact
    assert report.spatial_narrative.distal_context
    assert report.validation_plan.steps
    assert all(step.criterion is not None for step in report.validation_plan.steps)
    binding = next(step for step in report.validation_plan.steps if step.kind is ValidationKind.BINDING_ASSAY)
    assert binding.criterion is not None
    assert binding.criterion.curated_context is not None
    assert "15066177" in binding.criterion.curated_context
    assert all(item.external_predictor is None for item in report.physical_evidence)
    assert report.external_predictors
    assert all(item.invoked is False for item in report.external_predictors)
    for item in report.physical_evidence:
        if item.measurement is not None and item.measurement.name == "local_interaction_score_delta":
            text = f"{item.description} {' '.join(item.limitations)}".lower()
            assert "not a binding free energy" in text


def test_v82a_forward_and_reverse_keep_the_new_fields() -> None:
    service = create_default_service()
    forward = service.analyze(
        AnalysisRequest(
            structure=StructureInput(path=str(WT)),
            mutant_structure=StructureInput(path=str(MUT)),
            ligand=LigandSpec(identifier="MK1"),
            mutation=MutationSpec(notation="V82A", chain="A"),
        )
    )
    forward_resistance = next(
        item for item in forward.functional_hypotheses if item.function_type is FunctionType.DRUG_RESISTANCE
    )
    assert forward_resistance.resistance_classification is not None
    assert forward.spatial_narrative is not None
    assert any(step.criterion is not None for step in forward.validation_plan.steps)

    reverse = service.analyze(
        AnalysisRequest(
            structure=StructureInput(path=str(WT)),
            ligand=LigandSpec(identifier="MK1"),
            phenotype=PhenotypeSpec(name="drug_resistance"),
        )
    )
    assert reverse.reverse_candidates
    assert all(
        item.resistance_classification is not None
        and item.resistance_classification.resistance_class
        is ResistanceMechanismClass.INSUFFICIENT_EVIDENCE
        for item in reverse.reverse_candidates
    )
    assert any(
        "substrate-bound" in line
        for item in reverse.reverse_candidates
        for line in item.resistance_classification.evidence_needed
    )
    assert all(
        step.criterion is not None and step.criterion.curated_context is None
        for step in reverse.validation_plan.steps
    )


def test_new_modules_do_not_add_unverified_pmids() -> None:
    allowed = {"15066177"}
    roots = (
        ROOT / "src" / "psf_reasoner" / "reasoning",
        ROOT / "src" / "psf_reasoner" / "physical" / "external_predictors.py",
    )
    found: set[str] = set()
    files: list[Path] = []
    for root in roots:
        files.extend(root.rglob("*.py") if root.is_dir() else [root])
    for path in files:
        for token in path.read_text(encoding="utf-8").split():
            digits = "".join(character for character in token if character.isdigit())
            if len(digits) in {7, 8} and digits == token.strip("().,"):
                found.add(digits)
    assert found <= allowed
