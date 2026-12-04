# Related work used in this revision

PSF-Reasoner remains an auditable reasoning prototype. The items below are
sources for report labels and validation text. They were not reimplemented,
and their benchmarks were not imported.

The September 2026 evidence audit in `docs/EVIDENCE-REVIEW.md` still applies.
This revision does not add PMIDs, Ki/Kd/IC50 tables, or benchmark cases.
The only experimental number repeated from the literature is the one already
verified in `knowledge/literature_evidence.py`: HIV-1 protease V82A versus
indinavir (MK1), 3.3-fold Ki, PMID 15066177.

## Resistance-mechanism classes

Guerin N, Feichtner A, Stefan E, Kaserer T, Donald BR. Resistor: an algorithm
for predicting resistance mutations using Pareto optimization over multistate
protein design and mutational signatures. *Cell Systems*. 2022;13(10):830-843.e3.
[doi:10.1016/j.cels.2022.09.003](https://doi.org/10.1016/j.cels.2022.09.003).

RESISTOR, in the OSPREY protein-design suite, separates resistance that
weakens drug binding from resistance that strengthens endogenous-ligand
binding, and it expects a structure for each partner. PSF uses that split:

- `decreased_ligand_binding`
- `increased_substrate_binding`
- `conformational_or_stability` (not a RESISTOR output; added so a geometry
  or stability change is not forced into a binding class)
- `insufficient_evidence`

A class is written only when computed or observed evidence supports it.
Naming a substrate structure is not itself support. If that comparison is
absent, the report asks for a paired substrate-bound or endogenous-ligand
structure instead of inventing the comparison. PSF does not run K\*, Pareto
ranking, or mutational-signature scoring.

## Direct versus distal effects

Cheng L, Zheng K, Huang W, Chen HF, Yu Z. Probing physical intuition in large
language models through partner-dependent mutation prediction. *bioRxiv*.
2026.
[doi:10.64898/2026.10.09.757856](https://doi.org/10.64898/2026.10.09.757856).

That preprint separates judgments that can be read from the contact
neighborhood from indirect structural hypotheses, and it notes that a static
structure is a weak basis for the latter. PSF tags each mechanism
`direct_contact` or `distal_indirect`. The direct tag uses the coordinate
provider’s existing contact cutoff. An indirect or out-of-neighborhood
mechanism inferred from a static model carries a warning on the mechanism and
in `spatial_narrative.warnings`. Drafted text that states a ΔΔG or kcal/mol
figure not already present in the evidence is removed. No binding free energy
is filled in to replace it.

## External affinity methods

FoldX and Rosetta appear in the same preprint as external energy methods, and
PremPLI and mCSM-lig are the same kind of tool: predictors that PSF does not
own. The plugin registry names them. The evidence provider:

- skips a tool that is not installed
- imports a result only when the caller supplies one, or when `PSF_FOLDX=1`
  and `PSF_FOLDX_OUTPUT` points at a single explicit result file
- stores tool name, method, limitations, and provenance on
  `PhysicalEvidence.external_predictor`
- keeps `counts_as_psf_binding_free_energy` fixed to false and
  `calibration_status` heuristic

An ambiguous output file is skipped rather than parsed into a guessed number.
The local interaction score in `physical/energy.py` is unchanged and is still
described as a local score, not a binding free energy.

## Validation plans

Jacob B, Agarwal K, Baer M, Rice P, Raugei S. Beyond protein language models:
an agentic LLM framework for mechanistic enzyme design (Genie-CAT).
[arXiv:2511.19423](https://arxiv.org/abs/2511.19423).

Genie-CAT is cited for the requirement that a hypothesis say what would be
measured and how an observation would support or contradict it. PSF does not
add that paper’s agent, literature corpus, electrostatics workflow, or redox
model. Each existing validation step gains a `criterion` with `measure`,
`system`, `supports_if`, and `contradicts_if`. Literature is attached only
for the verified V82A/MK1 binding step.

## Report narrative

Lv L, Liu Y, Gao Y, Yuan L, Tian Y. RipplePLM: structural and property
decoupling for protein mutation effect generation.
[arXiv:2610.01891](https://arxiv.org/abs/2610.01891).

RipplePLM’s direct-distal cross-attention separates the mutation site’s
immediate contact neighborhood from multi-hop context. PSF uses that
organization in `PSFReport.spatial_narrative` and in the workbench. It does
not use a protein language model, a predicted contact map, or a text
generator, and the split is not presented as an accuracy improvement.

## Name collision

Liu et al., bioRxiv (2025), doi:10.1101/2025.07.21.665832, describe a
multimodal protein language model. One version of that preprint is titled
ProteinReasoner; another is titled “Modality-chain reasoning enables
multimodal protein modelling and design.” That model generates sequence and
structure. PSF-Reasoner is a different project: an evidence audit of
structural hypotheses for protein–ligand mutations. The shared word
“reasoner” does not mean the two systems perform the same task.

The manuscript that states this, and the small benchmark behind it, are
`paper/manuscript.md` and `benchmarks/mechanism_note/`.

## What remains true

- Confidence labels are uncalibrated heuristic weights.
- PSF is not a PremPLI-class or FoldX-class affinity predictor.
- The withdrawn 118-case golden set is not a benchmark.
- Indirect effects from one crystal structure, or from one crystal pair,
  stay hypotheses until an ensemble, a targeted mutant-state comparison, or
  a dynamics run is supplied.
