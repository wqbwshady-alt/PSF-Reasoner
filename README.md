# PSF-Reasoner

PSF-Reasoner is a bidirectional Physical-Structural-Functional reasoning system
for protein-ligand complexes and mutations.  It combines deterministic physical
computation with structured scientific reasoning to generate auditable,
evidence-backed hypotheses and validation plans.

The first version establishes stable scientific contracts and replaceable system
boundaries. Its built-in rules produce explicit, testable hypotheses; they do
not replace structure-derived measurements or experimental evidence.

## Reasoning directions

```text
Forward: mutation/physical perturbation → physical evidence
        → structural mechanism → functional hypothesis

Reverse: functional phenotype → candidate structural mechanism
        → required physical evidence → validation plan
```

Both directions cross-validate through a shared consistency checker.

## Quick start

Python 3.12 is the reference runtime.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'

# Forward: mutation → function
psf forward --structure examples/data/1hsg.cif --ligand MK1 --mutation V82A --chain A

# Forward with paired WT/mutant structures
psf forward --structure wild_type.pdb --mutant-structure v82a.pdb --ligand MK1 --mutation V82A --chain A

# Bidirectional: forward + reverse + consistency
psf analyze --structure examples/data/1sdt.cif --mutant-structure examples/data/1sdv.cif --ligand MK1 --mutation V82A --chain A --phenotype drug_resistance

# Reverse: phenotype → candidate mechanisms
psf reverse --structure examples/data/1hsg.cif --ligand MK1 --phenotype drug_resistance

# Web API + local workbench
uvicorn psf_reasoner.api.app:app --reload
```

The coordinate provider reads PDB/mmCIF structures and reports the nearest heavy-atom
distance and residue-ligand contact under a declared cutoff. Structure preparation
records missing atoms, alternate conformations, explicit waters, preparation
assumptions, and ligand atom typing inferred from local chemistry.

When an explicit `--mutant-structure` is supplied, PSF-Reasoner compares it to
the reference structure at the requested mutation site. It reports deltas for
nearest distance, contact state, residue SASA, ligand-shell geometry proxy, and
typed hydrogen-bond, salt-bridge, pi, hydrophobic-contact, and water-bridge
events. It also computes ligand-pocket residue membership, pocket residue-network
deltas, and a lightweight local interaction score.

If no mutant structure is supplied, the default local modeler attempts conservative
side-chain truncation cases such as V82A and marks the resulting evidence as
modelled. Unsupported mutations fall back to reference-only evidence instead of
fabricating coordinates. Local scores are reproducible structure-derived scores,
not binding free energies.

The built-in HIV-1 protease heuristic currently covers the MK1-bound V82A case
using the public RCSB 1SDT/1SDV structural benchmark and its primary literature
label. The label is qualitative and uncalibrated; it is not a numeric Ki,
Kd, IC50, or resistance fold-change substitute.

The September 2026 evidence audit retains nine literature-verified cases for
evaluation and excludes unverified records from calibration inputs. The first
end-to-end verified example is V82A/MK1. An independent PLIP comparison on
1SDT, 1SDV, and 1SDU is documented in `docs/interaction-validation.md`;
hydrogen bonds remain under-detected in the distributed crystal files, and
the three related structures do not establish cross-system accuracy.

## What this revision adds

The reasoning report now carries four evidence-gated labels. They organize
hypotheses. They do not make PSF-Reasoner an affinity predictor.

- **Resistance-mechanism class**, when the phenotype is drug resistance or the
  forward hypothesis is drug resistance. The classes follow the drug-versus-endogenous
  split used by RESISTOR in OSPREY (Guerin et al., *Cell Systems* 2022,
  [doi:10.1016/j.cels.2022.09.003](https://doi.org/10.1016/j.cels.2022.09.003)):
  decreased ligand binding, increased substrate or endogenous-ligand binding,
  a conformational or stability change, or insufficient evidence. A class is
  assigned only from computed or observed evidence. If no substrate-bound or
  endogenous-ligand structure is supplied, increased substrate binding is not
  assigned, and the report says that comparison is still required.
- **Direct versus distal scope** on each structural mechanism. A direct tag
  means the mutation site is inside the same ligand-contact cutoff the
  coordinate provider already uses. Indirect, network, and conformational
  hypotheses inferred from a static structure carry an explicit warning, for
  the reason discussed by Cheng, Zheng, Huang, Chen, and Yu
  (*bioRxiv* 2026,
  [doi:10.64898/2026.10.09.757856](https://doi.org/10.64898/2026.10.09.757856)).
  The engine does not invent a numeric binding free energy for that inference.
- **Sandboxed external predictors.** FoldX, Rosetta, PremPLI, and mCSM-lig are
  registered as external tools. If the binary is missing, the run records
  “not installed” and continues. A caller-supplied result, or a FoldX output
  file named by `PSF_FOLDX=1` and `PSF_FOLDX_OUTPUT`, is stored as computed
  evidence with the tool name, method, and limitations. That number is not a
  PSF binding free energy and is not a calibrated ΔΔG.
- **Testable validation steps.** Each step states what to measure, on which
  structure or assay, and which observation would support or contradict the
  hypothesis. This is the testability idea in Genie-CAT (Jacob et al.,
  [arXiv:2511.19423](https://arxiv.org/abs/2511.19423)), applied to the
  existing validation plan. The only literature sentence is the repository’s
  already verified V82A/MK1 label (PMID 15066177, 3.3-fold Ki, abstract).
- **Local versus distal narrative.** The report’s `spatial_narrative` separates
  the mutation site’s contact neighborhood from pocket-geometry and
  residue-network context, following the direct/distal organization in
  RipplePLM (Lv et al., [arXiv:2610.01891](https://arxiv.org/abs/2610.01891)).
  The workbench renders the same split. This is an explanation layout, not a
  claim of better accuracy.

Confidence remains heuristic. The workbench labels score bins as uncalibrated.
The September 2026 evidence audit still stands: do not treat the old 118-case
set as a benchmark, and do not read local interaction scores as binding free
energies.

The methods note and its hand-checked benchmark are in the repository:

```bash
psf evaluate-mechanisms
```

- Dataset: `benchmarks/mechanism_note/cases.json` (see that folder’s README)
- Results from the last local run: `benchmarks/mechanism_note/results/run.json`
- Manuscript: `paper/manuscript.md`

Details and citations are in `docs/RELATED-WORK.md`.

## Architecture

```
DELIVERY: CLI (typer) · FastAPI REST · Web Workbench
              │
              ▼
APPLICATION:  AnalysisService (orchestrator)
              AnalysisRunner (execution + persistence facade)
              │
     ┌────────┼────────┐
     ▼        ▼        ▼
 Physical  Reasoning  Consistency
 Evidence  Engines    & Verification
 Pipeline  (protocols)
              │
              ▼
SHARED KERNEL: Schemas (immutable Pydantic contracts)

INFRASTRUCTURE: Execution · Repository · LLM Gateway (side adapters)
```

**Core packages:**

| Package | Role |
|---------|------|
| `schemas/` | Shared Kernel — immutable scientific contracts (evidence, mechanisms, hypotheses, reports) |
| `physical/` | Deterministic computation — PDB/mmCIF parsing, interaction classification, pocket analysis, mutation modeling |
| `reasoning/` | Reasoning protocols + baseline engine — forward/reverse/consistency, all framework-neutral |
| `application/` | Orchestrator — `AnalysisService` coordinates the pipeline, `AnalysisRunner` provides the delivery facade |
| `infrastructure/` | Side adapters — execution backend, report repository, LLM provider gateway |
| `api/` + `cli.py` | Delivery adapters — FastAPI and Typer, no computation or reasoning logic |
| `bootstrap.py` | Composition root — wires default implementations |

**Design principles:**

- Physical and Reasoning are **peer capability domains** orchestrated by Application, not layers in a hierarchy.
- All reasoning engines (`Baseline`, `LLM`, `Hybrid`) implement the same `ForwardReasoner` / `ReverseReasoner` / `ConsistencyChecker` protocols.
- Evidence status (`observed` | `computed` | `inferred` | `required`) makes the distinction between measurement, computation, and prediction explicit.
- Every claim has a stable ID and `supports`/`contradicts` references — the full causal graph is auditable.
- Core domain code never imports FastAPI, Typer, task queues, or vendor SDKs.

See `docs/architecture.md` for the full system panorama, extension rules, and scientific-status semantics.
