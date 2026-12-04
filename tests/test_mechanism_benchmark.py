"""The mechanism-note benchmark stays stratified and does not invent scores."""

from __future__ import annotations

import json
from pathlib import Path

from psf_reasoner.evaluation.mechanism_benchmark import (
    DEFAULT_DATASET,
    DEFAULT_RESULTS,
    evaluate_dataset,
    load_dataset,
)

ROOT = Path(__file__).resolve().parents[1]
KNOWN_BAD_PMIDS = {
    "2548654",
    "12730686",
    "15632378",
    "8345919",
    "11258910",
    "11527979",
    "19692680",
    "24722272",
}
ALLOWED_RELATIVE_KI = {3.3, 0.16}


def _pmids(case: dict) -> set[str]:
    found = set()
    if case.get("pmid"):
        found.add(str(case["pmid"]))
    found.update(str(item) for item in case.get("pmids") or [])
    return found


def test_dataset_statuses_are_exclusive_and_ki_fields_stay_pending() -> None:
    dataset = load_dataset()
    statuses = {case["verification_status"] for case in dataset["cases"]}
    assert statuses == {"verified", "partial", "excluded"}
    assert dataset["dataset_id"] == "psf-mechanism-note-v1"
    relative = []
    for case in dataset["cases"]:
        assert case["absolute_ki"] is None
        if case["relative_ki_fold_vs_wt"] is not None:
            relative.append(case["relative_ki_fold_vs_wt"])
        assert _pmids(case).isdisjoint(KNOWN_BAD_PMIDS)
        assert "118" not in case["case_id"]
    assert set(relative) == ALLOWED_RELATIVE_KI
    liu = next(case for case in dataset["cases"] if case["case_id"] == "LIU2008-FLAP-SERIES")
    assert liu["verification_status"] == "partial"
    assert liu["mutation"] is None
    assert liu["n_cases_named_in_note"] == 6
    shen_l90m = next(case for case in dataset["cases"] if case["case_id"] == "HIV1PR-L90M-APV-SHEN2010")
    assert shen_l90m["literature_mechanism_class"] == "catalytic_efficiency_change"
    assert shen_l90m["mutant_pdb"] is None
    assert shen_l90m["runnable"] is False


def test_evaluation_leaves_unrun_cases_blank_and_does_not_pool_statuses() -> None:
    payload = evaluate_dataset(DEFAULT_DATASET)
    assert "ddg_rmse" not in payload["metrics_by_verification_status"]
    assert payload["not_primary"] == ["ddg_rmse"]
    assert payload["metrics_by_verification_status"]["pooled_across_verification_status"] is None
    by_id = {row["case_id"]: row for row in payload["cases"]}
    v82a = by_id["HIV1PR-V82A-MK1"]
    l90m = by_id["HIV1PR-L90M-MK1"]
    assert v82a["ran"] is True
    assert v82a["verification_status"] == "verified"
    assert v82a["predicted_resistance_class"] == "decreased_ligand_binding"
    assert v82a["exact_class_agreement"] is True
    assert v82a["traceability_consistent"] is True
    assert v82a["calibration_status"] == "heuristic"
    assert v82a["external_predictor_values"] == []
    assert l90m["ran"] is True
    assert l90m["verification_status"] == "partial"
    assert l90m["predicted_resistance_class"] == "decreased_ligand_binding"
    assert l90m["exact_class_agreement"] is None
    assert l90m["negative_control_avoids_decreased_binding"] is False
    for row in payload["cases"]:
        if row["case_id"] in {v82a["case_id"], l90m["case_id"]}:
            continue
        assert row["ran"] is False
        assert row["predicted_resistance_class"] is None
        assert row["exact_class_agreement"] is None
        assert row["insufficient_evidence"] is None
    verified = payload["metrics_by_verification_status"]["verified"]
    partial = payload["metrics_by_verification_status"]["partial"]
    excluded = payload["metrics_by_verification_status"]["excluded"]
    assert verified["exact_class_agreement"] == {"hits": 1, "total": 1, "rate": 1.0}
    assert verified["completed_runs"] == 1
    assert partial["negative_control_avoids_decreased_binding"] == {"hits": 0, "total": 1, "rate": 0.0}
    assert partial["exact_class_agreement"] is None
    assert excluded["completed_runs"] == 0
    assert all(item["invoked"] is False for item in payload["external_predictors"])
    assert all(item["treated_as_psf_binding_free_energy"] is False for item in payload["external_predictors"])
    committed = json.loads(DEFAULT_RESULTS.read_text(encoding="utf-8"))
    committed_classes = {row["case_id"]: row["predicted_resistance_class"] for row in committed["cases"]}
    fresh_classes = {row["case_id"]: row["predicted_resistance_class"] for row in payload["cases"]}
    assert fresh_classes == committed_classes


def test_readme_points_at_the_dataset() -> None:
    text = (ROOT / "benchmarks" / "mechanism_note" / "README.md").read_text(encoding="utf-8")
    assert "psf evaluate-mechanisms" in text
    assert "118" in text
    assert "verified" in text and "partial" in text and "excluded" in text
