# Mechanism-note benchmark

Scored dataset for `paper/manuscript.md`. It is not a ΔΔG benchmark. The
withdrawn 118-case golden set (`docs/EVIDENCE-REVIEW.md`) is not here.

Each record has one verification status: `verified`, `partial`, or `excluded`.
`psf evaluate-mechanisms` reports those splits separately and does not pool them.
A previous one-case verified rate is not a general accuracy.

Verified paired structures are the 2004 V82A/indinavir case and the Shen et al.
2010 amprenavir series (PMID 20695887), including the L90M catalytic-efficiency
control. Partial but runnable cases are L90M/indinavir, the Liu et al. 2008
flap series (PMID 18597780; wild-type coordinates are earlier depositions), and
the Yun EGFR pairs. Case 20 has no double-mutant gefitinib crystal and is an
unpaired insufficient-evidence probe. It is not compared with 2JIT or 2JIU.
ABL1 T315I and D30N–nelfinavir stay excluded because first-hand tables were not
opened.

Absolute Ki for PMID 15066177 is null. Other Ki, Kd, and Km strings are copied
from the hand-checked note. “Mildly decreased” is stored as
`decreased_ligand_binding` plus the fold, because the program has no mild bin.

Coordinate files for the named PDB entries live in `examples/data/` and were
taken from the public RCSB downloads of those entries.

```bash
psf evaluate-mechanisms
```

The command writes `results/run.json`. FoldX, Rosetta, PremPLI, and mCSM-lig
are skipped when they are not installed. Their numbers are never a PSF binding
free energy. ΔΔG RMSE is not computed.
