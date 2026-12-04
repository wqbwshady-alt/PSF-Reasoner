# Mechanism-note benchmark

This folder is the scored dataset for the methods note in `paper/manuscript.md`.
It is not a ΔΔG benchmark. The withdrawn 118-case golden set
(`docs/EVIDENCE-REVIEW.md`) is not in this folder and must not be copied back in.

`cases.json` keeps three verification statuses apart:

| Status | Meaning |
| --- | --- |
| `verified` | The hand-checked note accepts the recorded structural or literature fact. |
| `partial` | A fact is recorded, but a comparison the note itself flags is incomplete. |
| `excluded` | Named only to say it was left out. Not scored. |

A record has one status. The evaluation command does not average verified and
partial cases into one accuracy.

## What is filled in

Only facts from the hand-checked note are stored. Missing Ki values, assay
conditions, mutant PDB IDs, and unnamed mutations are `null` and marked
pending. They were not filled from reviews or from the withdrawn golden set.

- Case 1, verified: HIV-1 protease V82A / MK1, PDB 1SDT and 1SDV, PMID 15066177, relative Ki 3.3-fold. Absolute Ki pending.
- Case 2, partial: L90M / indinavir, PDB 1SDT and 1SDU, same paper, relative Ki 0.16 (sensitization in that assay, not clinical resistance). Absolute Ki pending.
- Cases 3–8, verified: Shen et al. 2010 amprenavir series, PMID 20695887 / PMC2975871, paired in that paper with 3NU3. Mutations: V32I, I50V, I54M, I54V, I84V, L90M. Case 8 is a catalytic-efficiency change, not an inhibitor-binding decrease. Mutant PDB IDs and Ki values are pending, so these cases are not run.
- Cases 9–14, partial: one series record for Liu et al. 2008, PMID 18597780 / PMC2754059. Individual mutations were not named in the hand-checked note, so they are not invented as six rows. WT structures cited there are earlier depositions (2IEN, 3OXC replacing obsolete 2NMW).
- EGFR, partial: L858R and G719S (mostly sensitization or mixed) and L858R/T790M versus gefitinib (classic resistance, no paired ligand-bound crystal). PMIDs 17349580 / PMC1939942 and 18227510 / PMC2538882. No Km/Kd values are stored. The note’s cases 18–20 were not given mutation names and are not invented.
- Excluded, not scored: ABL1 T315I and HIV-1 protease D30N–nelfinavir, because first-hand Ki/Kd tables were not opened.

No verified substrate-bound pair is in the set.

## Run

From the repository root, with the package installed:

```bash
psf evaluate-mechanisms
```

The command writes `benchmarks/mechanism_note/results/run.json`. A case is
left blank when the paired structures or the mutation are not available.
FoldX, mCSM-lig, PremPLI, and Rosetta are probed and skipped when they are
not installed. Their absence is not filled with a score, and a score they
did produce would stay an external number, not a PSF binding free energy.

Primary metrics, each reported inside one verification status:

- literature mechanism-class agreement, only where the literature class is one of the four PSF classes and the case actually ran
- a separate negative-control check for literature classes outside that taxonomy (sensitization, catalytic-efficiency change): whether the run avoided `decreased_ligand_binding`
- insufficient-evidence rate among completed runs
- traceability: every `supports` / `contradicts` / `expected_evidence` id resolves inside the report

ΔΔG RMSE is not computed.
