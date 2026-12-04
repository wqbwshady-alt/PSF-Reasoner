"""Run the mechanism-note benchmark without inventing missing results.

Primary metrics are literature mechanism-class agreement, the
insufficient-evidence rate, and claim traceability. They are reported
separately for verified, partial, and excluded records. ΔΔG RMSE is not a
metric. External affinity tools are probed and skipped when not installed.
"""

from __future__ import annotations

import json
from pathlib import Path

from psf_reasoner.bootstrap import create_default_service
from psf_reasoner.physical.external_predictors import probe_external_predictors
from psf_reasoner.physical.structure import StructureAnalysisError
from psf_reasoner.schemas.function import FunctionType
from psf_reasoner.schemas.inputs import (
    AnalysisRequest,
    LigandSpec,
    MutationSpec,
    PhenotypeSpec,
    StructureInput,
)

PSF_MECHANISM_CLASSES = frozenset(
    {
        "decreased_ligand_binding",
        "increased_substrate_binding",
        "conformational_or_stability",
        "insufficient_evidence",
    }
)
NEGATIVE_CONTROL_CLASSES = frozenset(
    {
        "sensitization",
        "catalytic_efficiency_change",
        "not_simple_binding_decrease",
    }
)
VERIFICATION_STATUSES = frozenset({"verified", "partial", "excluded"})

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATASET = _REPO_ROOT / "benchmarks" / "mechanism_note" / "cases.json"
DEFAULT_RESULTS = _REPO_ROOT / "benchmarks" / "mechanism_note" / "results" / "run.json"
_DATA_DIR = _REPO_ROOT / "examples" / "data"


def load_dataset(path: Path | None = None) -> dict:
    dataset_path = path or DEFAULT_DATASET
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    _validate_dataset(payload)
    return payload


def evaluate_dataset(path: Path | None = None) -> dict:
    """Run every case that has local paired structures. Leave the rest blank."""
    dataset = load_dataset(path)
    service = create_default_service()
    case_results = [_evaluate_case(service, case) for case in dataset["cases"]]
    return {
        "dataset_id": dataset["dataset_id"],
        "primary_metrics": [
            "literature_mechanism_class_agreement",
            "insufficient_evidence_rate",
            "traceability",
        ],
        "not_primary": ["ddg_rmse"],
        "pooling": (
            "Verified, partial, and excluded records are not pooled. "
            "A blank run contributes no numeric metric."
        ),
        "external_predictors": [
            {
                "tool_name": item.tool_name,
                "available": item.available,
                "invoked": item.invoked,
                "note": item.note,
                "treated_as_psf_binding_free_energy": False,
            }
            for item in probe_external_predictors()
        ],
        "cases": case_results,
        "metrics_by_verification_status": _metrics_by_status(case_results),
    }


def _validate_dataset(payload: dict) -> None:
    seen: set[str] = set()
    for case in payload["cases"]:
        status = case["verification_status"]
        if status not in VERIFICATION_STATUSES:
            raise ValueError(f"{case.get('case_id')} has unknown status {status}")
        case_id = case["case_id"]
        if case_id in seen:
            raise ValueError(f"duplicate case_id {case_id}")
        seen.add(case_id)
        pmids = {str(case.get("pmid") or "")}
        pmids.update(str(item) for item in case.get("pmids") or [])
        if "15066177" in pmids and case.get("absolute_ki") is not None:
            raise ValueError(f"{case_id} fills an absolute Ki for PMID 15066177; that PDF was not opened")
        mode = case.get("run_mode", "paired")
        if case["runnable"] and mode == "paired" and (not case.get("mutation") or not case.get("mutant_pdb")):
            raise ValueError(f"{case_id} is marked runnable without a mutation and mutant structure")
        if case["runnable"] and mode == "single_structure" and case.get("mutant_pdb"):
            raise ValueError(f"{case_id} is an unpaired probe but names a mutant structure")
        if case.get("mutant_pdb") in {"2JIT", "2JIU"} and case.get("ligand") == "IRE":
            raise ValueError(f"{case_id} pairs gefitinib with 2JIT or 2JIU; that comparison is not allowed")


def _evaluate_case(service, case: dict) -> dict:
    base = {
        "case_id": case["case_id"],
        "case_number": case["case_number"],
        "verification_status": case["verification_status"],
        "literature_mechanism_class": case["literature_mechanism_class"],
        "ran": False,
        "blank_reason": None,
        "predicted_resistance_class": None,
        "exact_class_agreement": None,
        "negative_control_avoids_decreased_binding": None,
        "insufficient_evidence": None,
        "traceability_consistent": None,
        "unresolved_ids": [],
        "calibration_status": None,
        "external_predictor_values": [],
        "run_mode": case.get("run_mode", "paired"),
        "wt_pdb": case.get("wt_pdb"),
        "mutant_pdb": case.get("mutant_pdb"),
    }
    if case["verification_status"] == "excluded":
        base["blank_reason"] = "excluded from the scored set"
        return base
    if not case["runnable"]:
        base["blank_reason"] = case["notes"]
        return base
    mode = case.get("run_mode", "paired")
    wt = _resolve_structure(case.get("wt_pdb"))
    mutant = _resolve_structure(case.get("mutant_pdb")) if mode == "paired" else None
    if wt is None or (mode == "paired" and mutant is None):
        base["blank_reason"] = "Required structure files are not in examples/data. No result was invented."
        return base
    phenotype = None
    if case.get("request_phenotype"):
        phenotype = PhenotypeSpec(name=case["request_phenotype"])
    request = AnalysisRequest(
        structure=StructureInput(path=str(wt)),
        mutant_structure=StructureInput(path=str(mutant)) if mutant is not None else None,
        ligand=LigandSpec(identifier=case["ligand"]),
        mutation=MutationSpec(notation=case["mutation"], chain=case.get("chain")),
        phenotype=phenotype,
    )
    try:
        report = service.analyze(request)
    except (StructureAnalysisError, ValueError) as error:
        base["blank_reason"] = f"analysis failed: {error}"
        return base
    predicted = _resistance_class(report)
    literature = case["literature_mechanism_class"]
    consistent, unresolved = _traceability(report)
    external_values = [
        {
            "tool_name": item.external_predictor.tool_name,
            "value": item.measurement.value if item.measurement else None,
            "unit": item.measurement.unit if item.measurement else None,
            "counts_as_psf_binding_free_energy": False,
        }
        for item in report.physical_evidence
        if item.external_predictor is not None
    ]
    base.update(
        {
            "ran": True,
            "blank_reason": None,
            "report_id": report.report_id,
            "predicted_resistance_class": predicted,
            "exact_class_agreement": _exact_agreement(predicted, literature),
            "negative_control_avoids_decreased_binding": _negative_control(predicted, literature),
            "insufficient_evidence": predicted == "insufficient_evidence",
            "traceability_consistent": consistent,
            "unresolved_ids": unresolved,
            "calibration_status": report.calibration_status.value,
            "external_predictor_values": external_values,
            "supporting_evidence": _supporting_evidence(report, predicted),
            "classification_basis": _classification_basis(report),
            "unpaired_insufficient": (
                predicted == "insufficient_evidence"
                if case.get("expected_behavior") == "insufficient_evidence"
                else None
            ),
        }
    )
    return base


def _classification_basis(report) -> str | None:
    for hypothesis in report.functional_hypotheses:
        if hypothesis.function_type is not FunctionType.DRUG_RESISTANCE:
            continue
        classification = hypothesis.resistance_classification
        if classification is None:
            return None
        return classification.basis
    return None


def _resistance_class(report) -> str | None:
    for hypothesis in report.functional_hypotheses:
        if hypothesis.function_type is FunctionType.DRUG_RESISTANCE:
            classification = hypothesis.resistance_classification
            if classification is None:
                return None
            return classification.resistance_class.value
    return None


def _exact_agreement(predicted: str | None, literature: str) -> bool | None:
    """Exact match only when the literature class is a PSF taxonomy class."""
    if literature not in PSF_MECHANISM_CLASSES:
        return None
    if predicted is None:
        return False
    return predicted == literature


def _negative_control(predicted: str | None, literature: str) -> bool | None:
    """Outside-taxonomy labels are not scored as exact class matches.

    Sensitization and a catalytic-efficiency control are successes on this
    check only when the run does not assert decreased ligand binding.
    ``None`` means the case is not in that check.
    """
    if literature not in NEGATIVE_CONTROL_CLASSES:
        return None
    if predicted is None:
        return False
    return predicted != "decreased_ligand_binding"


def _supporting_evidence(report, predicted: str | None) -> list[dict]:
    if predicted is None:
        return []
    for hypothesis in report.functional_hypotheses:
        classification = hypothesis.resistance_classification
        if hypothesis.function_type is not FunctionType.DRUG_RESISTANCE or classification is None:
            continue
        by_id = {item.id: item for item in report.physical_evidence}
        rows = []
        for evidence_id in classification.supporting_evidence_ids:
            item = by_id.get(evidence_id)
            if item is None:
                rows.append({"id": evidence_id, "status": "missing_from_report"})
                continue
            measurement = item.measurement
            rows.append(
                {
                    "id": evidence_id,
                    "status": item.status.value,
                    "evidence_type": item.evidence_type.value,
                    "measurement": measurement.name if measurement else None,
                    "value": measurement.value if measurement else None,
                    "unit": measurement.unit if measurement else None,
                    "direction": measurement.direction.value if measurement else None,
                }
            )
        return rows
    return []


def _traceability(report) -> tuple[bool, list[str]]:
    claims = (
        *report.physical_evidence,
        *report.structural_mechanisms,
        *report.functional_hypotheses,
        *report.reverse_candidates,
        *report.consistency_checks,
    )
    known = {claim.id for claim in claims}
    unresolved: list[str] = []
    for claim in claims:
        for ref in (*claim.supports, *claim.contradicts):
            if ref not in known:
                unresolved.append(ref)
    for candidate in report.reverse_candidates:
        for ref in candidate.expected_evidence:
            if ref not in known:
                unresolved.append(ref)
    return (not unresolved), unresolved


def _metrics_by_status(case_results: list[dict]) -> dict:
    grouped: dict[str, dict] = {}
    for status in ("verified", "partial", "excluded"):
        rows = [row for row in case_results if row["verification_status"] == status]
        completed = [row for row in rows if row["ran"]]
        exact_rows = [row for row in completed if row["exact_class_agreement"] is not None]
        exact_hits = sum(1 for row in exact_rows if row["exact_class_agreement"])
        negative_rows = [
            row for row in completed if row["negative_control_avoids_decreased_binding"] is not None
        ]
        negative_hits = sum(1 for row in negative_rows if row["negative_control_avoids_decreased_binding"])
        insufficient = sum(1 for row in completed if row["insufficient_evidence"])
        traceable = sum(1 for row in completed if row["traceability_consistent"])
        unpaired_rows = [row for row in completed if row.get("unpaired_insufficient") is not None]
        unpaired_hits = sum(1 for row in unpaired_rows if row["unpaired_insufficient"])
        grouped[status] = {
            "records": len(rows),
            "completed_runs": len(completed),
            "left_blank": len(rows) - len(completed),
            "exact_class_agreement": _rate(exact_hits, len(exact_rows)),
            "negative_control_avoids_decreased_binding": _rate(negative_hits, len(negative_rows)),
            "insufficient_evidence_rate": _rate(insufficient, len(completed)),
            "unpaired_insufficient_evidence": _rate(unpaired_hits, len(unpaired_rows)),
            "traceability_rate": _rate(traceable, len(completed)),
        }
    grouped["pooled_across_verification_status"] = None
    return grouped


def _rate(hits: int, total: int) -> dict | None:
    if total == 0:
        return None
    return {"hits": hits, "total": total, "rate": round(hits / total, 3)}


def _resolve_structure(pdb_id: str | None) -> Path | None:
    if not pdb_id:
        return None
    candidates = (
        f"{pdb_id.lower()}.cif",
        f"{pdb_id.upper()}.cif",
        f"{pdb_id.lower()}.pdb",
        f"{pdb_id.upper()}.pdb",
    )
    for name in candidates:
        path = _DATA_DIR / name
        if path.is_file():
            return path
    return None


def write_results(payload: dict, path: Path | None = None) -> Path:
    output = path or DEFAULT_RESULTS
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return output


def main() -> None:
    payload = evaluate_dataset()
    path = write_results(payload)
    print(json.dumps({"results": str(path), "metrics": payload["metrics_by_verification_status"]}, indent=2))


if __name__ == "__main__":
    main()
