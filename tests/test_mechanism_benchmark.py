"""The mechanism-note benchmark stays stratified and does not invent scores."""

from __future__ import annotations

import json

from psf_reasoner.evaluation.mechanism_benchmark import (
    DEFAULT_DATASET,
    DEFAULT_RESULTS,
    evaluate_dataset,
    load_dataset,
)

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


def _pmids(case: dict) -> set[str]:
    found = set()
    if case.get("pmid"):
        found.add(str(case["pmid"]))
    found.update(str(item) for item in case.get("pmids") or [])
    return found


def test_dataset_keeps_hand_checked_facts_and_statuses_apart() -> None:
    dataset = load_dataset()
    by_id = {case["case_id"]: case for case in dataset["cases"]}
    assert {case["verification_status"] for case in dataset["cases"]} == {
        "verified",
        "partial",
        "excluded",
    }
    v82a = by_id["HIV1PR-V82A-MK1"]
    assert v82a["verification_status"] == "verified"
    assert v82a["relative_ki_fold_vs_wt"] == 3.3
    assert v82a["absolute_ki"] is None
    assert v82a["wt_pdb"] == "1SDT" and v82a["mutant_pdb"] == "1SDV"
    l90m = by_id["HIV1PR-L90M-MK1"]
    assert l90m["verification_status"] == "partial"
    assert l90m["relative_ki_fold_vs_wt"] == 0.16
    assert l90m["absolute_ki"] is None
    assert l90m["literature_mechanism_class"] == "sensitization"
    shen = by_id["HIV1PR-L90M-APV-SHEN2010"]
    assert shen["verification_status"] == "verified"
    assert shen["literature_mechanism_class"] == "catalytic_efficiency_change"
    assert shen["relative_ki_fold_vs_wt"] == 1
    assert shen["relative_kcat_km"] == 11.2
    assert shen["mutant_pdb"] == "3NUO"
    assert by_id["HIV1PR-I54M-APV-SHEN2010"]["mutant_pdb"] == "3NU6"
    assert "1-99" in by_id["HIV1PR-I54M-APV-SHEN2010"]["notes"]
    unpaired = by_id["EGFR-L858R-T790M-GEFITINIB-UNPAIRED"]
    assert unpaired["run_mode"] == "single_structure"
    assert unpaired["mutant_pdb"] is None
    assert unpaired["wt_pdb"] == "2ITZ"
    assert unpaired["expected_behavior"] == "insufficient_evidence"
    assert unpaired["mutant_pdb"] not in {"2JIT", "2JIU"}
    for case in dataset["cases"]:
        assert _pmids(case).isdisjoint(KNOWN_BAD_PMIDS)
        if "15066177" in _pmids(case):
            assert case["absolute_ki"] is None


def test_evaluation_reports_splits_separately_and_keeps_known_misses() -> None:
    payload = evaluate_dataset(DEFAULT_DATASET)
    assert payload["not_primary"] == ["ddg_rmse"]
    metrics = payload["metrics_by_verification_status"]
    assert metrics["pooled_across_verification_status"] is None
    assert metrics["verified"]["exact_class_agreement"] == {"hits": 3, "total": 6, "rate": 0.5}
    assert metrics["verified"]["negative_control_avoids_decreased_binding"] == {
        "hits": 1,
        "total": 1,
        "rate": 1.0,
    }
    assert metrics["partial"]["exact_class_agreement"]["total"] == 7
    assert metrics["partial"]["exact_class_agreement"]["hits"] == 2
    assert metrics["verified"]["completed_runs"] == 7
    assert metrics["partial"]["completed_runs"] == 13
    by_id = {row["case_id"]: row for row in payload["cases"]}
    assert by_id["HIV1PR-V82A-MK1"]["predicted_resistance_class"] == "decreased_ligand_binding"
    assert by_id["HIV1PR-L90M-MK1"]["predicted_resistance_class"] == "decreased_ligand_binding"
    assert by_id["HIV1PR-L90M-MK1"]["negative_control_avoids_decreased_binding"] is False
    assert by_id["HIV1PR-L90M-APV-SHEN2010"]["predicted_resistance_class"] != "decreased_ligand_binding"
    assert by_id["HIV1PR-L90M-APV-SHEN2010"]["negative_control_avoids_decreased_binding"] is True
    unpaired = by_id["EGFR-L858R-T790M-GEFITINIB-UNPAIRED"]
    assert unpaired["mutant_pdb"] is None
    assert unpaired["predicted_resistance_class"] == "insufficient_evidence"
    assert unpaired["unpaired_insufficient"] is True
    assert all(item["invoked"] is False for item in payload["external_predictors"])
    assert all(item["treated_as_psf_binding_free_energy"] is False for item in payload["external_predictors"])
    committed = json.loads(DEFAULT_RESULTS.read_text(encoding="utf-8"))
    fresh = {row["case_id"]: row["predicted_resistance_class"] for row in payload["cases"]}
    stored = {row["case_id"]: row["predicted_resistance_class"] for row in committed["cases"]}
    assert fresh == stored
