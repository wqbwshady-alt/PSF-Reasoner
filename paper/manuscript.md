# PSF-Reasoner: evidence-gated mechanistic hypotheses for protein–ligand mutations

Zeng Bowen (曾博文)

Affiliation is not recorded in this repository and is not invented here.

This manuscript is a software and methods note. It has not been submitted.

## Abstract

Predicting how a protein mutation changes ligand binding is often reported as a binding free-energy difference. PSF-Reasoner does not make that prediction. It is a bidirectional reasoning program for protein–ligand complexes. In the forward direction a mutation is linked to computed or observed structural evidence, then to a structural mechanism, then to a functional hypothesis. In the reverse direction a phenotype is linked to candidate mechanisms and to the evidence those mechanisms still require. Claims carry stable identifiers and support or contradiction links. Evidence is marked observed, computed, inferred, or required. A numeric confidence remains on the report only as an uncalibrated heuristic.

This note describes that contract and a small hand-checked benchmark that does not reuse a withdrawn 118-case set. The primary evaluation is whether a resistance-mechanism class agrees with the literature class, how often the class is left as insufficient evidence, and whether claim links resolve. Two cases could be run on structures already in the repository. For HIV-1 protease V82A with indinavir (PDB 1SDT/1SDV), the literature class is decreased ligand binding and the program assigned that class. For L90M with indinavir (PDB 1SDT/1SDU), the same paper reports sensitization (relative Ki 0.16), and the program still assigned decreased ligand binding from a 0.222 Å increase in nearest heavy-atom distance. That disagreement is reported. Twelve other records were left blank because a paired mutant structure, a named mutation, or a first-hand table was missing. FoldX, Rosetta, PremPLI, and mCSM-lig were not installed and contributed no scores. Absolute Ki values were not filled in. PSF-Reasoner is not a calibrated affinity method.

## Introduction

A mutation at a drug-binding site can weaken inhibitor binding, strengthen binding of the endogenous ligand or substrate, or change conformation or stability. Those are different hypotheses. They call for different measurements. A single ΔΔG, even when it is accurate, does not say which hypothesis is in play, and a score computed from one crystal structure is not itself an experiment.

PSF-Reasoner is a local, inspectable prototype for keeping that distinction explicit. The user supplies a reference structure, an optional mutant structure, a ligand identifier, a mutation, and an optional phenotype. The program returns a report whose claims point at the evidence that supports or contradicts them, plus the evidence that is still missing and a validation plan that says what observation would count for or against each hypothesis. The flagship example is HIV-1 protease V82A bound to the indinavir ligand MK1, using the public entries 1SDT and 1SDV.

The software is not offered as a replacement for FoldX, Rosetta, PremPLI, or mCSM-lig. Those methods estimate affinity changes. This note evaluates something narrower: whether the mechanism label the program is willing to assert matches a hand-checked literature label, whether it abstains when the evidence is insufficient, and whether the report’s links can be traced. The evaluation set is small on purpose. A previous 118-case “golden set” in this repository was withdrawn after an audit found wrong PMIDs and fabricated fillers (`docs/EVIDENCE-REVIEW.md`, 10 September 2026). Those cases are not restored here.

## Related work

**Affinity predictors.** PremPLI estimates the effect of a missense mutation on protein–ligand affinity with a structure-based machine-learning model (Sun et al., 2021). mCSM-lig uses graph-based signatures of the wild-type complex for the same kind of quantitative task (Pires et al., 2016). FoldX is an empirical energy function and web server whose mutant-modelling and energy differences are widely used as ΔΔG-style scores (Schymkowitz et al., 2005). Rosetta’s all-atom energy function is used in the same neighborhood of macromolecular modelling (Alford et al., 2017). PSF-Reasoner can register these tools. In this study none of them was installed. The program records that fact and does not invent a number. If a result is supplied later, the schema forces it to remain an external, sandboxed value. It cannot be relabelled as a PSF binding free energy.

**Resistance mechanisms.** RESISTOR, in the OSPREY protein-design suite, separates mutations that weaken drug binding from mutations that strengthen endogenous-ligand binding, and it expects a structure of each complex (Guerin et al., 2022). PSF-Reasoner borrows that split as an evidence-gated label: decreased ligand binding, increased substrate or endogenous-ligand binding, a conformational or stability change, or insufficient evidence. It does not run K* or Pareto optimisation. Increased substrate binding is not assigned unless a substrate or endogenous-ligand comparison was actually supplied. This benchmark contains no verified substrate-bound pair, so that class is not scored.

**Direct and distal effects.** A static coordinate model is a weak basis for an indirect or conformational story. Cheng et al. (2026) discuss that limit in the setting of partner-dependent mutation judgments. RipplePLM organises a mutation description into the immediate contact neighborhood and more distal context (Lv et al., 2026). PSF-Reasoner uses those ideas only as report structure: a mechanism is tagged direct or distal, and an indirect tag inferred from a static structure carries a warning. The tag is not an accuracy claim.

**A different “ProteinReasoner”.** Liu et al. (2025) describe a multimodal protein language model. One version of that preprint is titled ProteinReasoner; another is titled “Modality-chain reasoning enables multimodal protein modelling and design” (doi:10.1101/2025.07.21.665832). That system models sequence, evolutionary profile, and structure for design and fitness tasks. PSF-Reasoner does not. The shared word “reasoner” is a name collision, not a shared method.

## Methods

### Report contract

Physical evidence is produced by deterministic readers of the supplied PDB or mmCIF coordinates: distances, contacts, typed interactions, pocket-network summaries, and a local interaction score. The local score is a weighted count of typed contacts plus a short-range clash term. Its unit is `local_score_units`. A positive mutant-minus-wild-type delta means a less favorable local score. It is not a binding free energy. The evidence status is one of observed, computed, inferred, or required. Required items are predictions to test, not results.

Structural mechanisms and functional hypotheses are claims with identifiers. Each claim may list `supports` and `contradicts` identifiers. A reverse candidate also lists the evidence identifiers it expects. The baseline reasoner is a set of explicit rules. An optional language-model reasoner implements the same interfaces. This evaluation used the baseline. Numeric confidence values are still emitted for compatibility, and `calibration_status` is `heuristic`. The workbench now labels the high, middle, and low bins as uncalibrated heuristic bins rather than as strengths of proof. No probability is claimed. The gate that would be required before calling a score calibrated is not met.

When the phenotype is drug resistance, or when the forward pass states a drug-resistance hypothesis, a resistance class is attached only if computed or observed evidence supports it. Inferred residue-property priors and required predictions do not qualify. The classes are decreased ligand binding, increased substrate binding, conformational or stability change, and insufficient evidence. Direct-contact mechanisms use the coordinate reader’s 4.0 Å heavy-atom cutoff. Network, allosteric, and conformational mechanisms are tagged distal or indirect, with a warning when the inference comes from a static structure. Drafted text that states a kcal/mol or ΔΔG figure not already present in the evidence is removed.

### Benchmark

The dataset is `benchmarks/mechanism_note/cases.json`. Each record has exactly one of three verification statuses: verified, partial, or excluded. The evaluation does not average across those statuses. Fields that the hand-checked note left open are JSON null. In particular, no absolute Ki, no assay buffer, and no mutant PDB identifier was added from a review or from memory.

The records are:

1. Verified. HIV-1 protease V82A, ligand MK1 (indinavir), wild-type PDB 1SDT, mutant PDB 1SDV, PMID 15066177. Relative Ki 3.3-fold versus wild type. Literature class: decreased ligand binding. Absolute Ki and assay conditions are pending because the 2004 Wiley PDF could not be opened.
2. Partial. L90M, indinavir, 1SDT versus 1SDU, same paper. Relative Ki 0.16, which is sensitization in that assay, not clinical resistance. Literature class: sensitization, which is outside the four PSF classes. Absolute Ki pending for the same reason.
3–7. Verified as members of the Shen et al. (2010) amprenavir series (PMID 20695887, PMC2975871), with same-paper pairs against 3NU3: V32I, I50V, I54M, I54V, and I84V. Mutant PDB identifiers and Ki values were not in the hand-checked note. Literature mechanism class is pending. Not run.
8. Verified, same series. L90M is a catalytic-efficiency change control, not an inhibitor-binding decrease. Mutant PDB identifier pending. Not run.
9–14. Partial, stored as one series record rather than six invented mutation rows. Liu et al. (2008), PMID 18597780, PMC2754059. The hand-checked note says the wild-type structures are earlier depositions (2IEN, and 3OXC replacing obsolete 2NMW) and does not name the six mutations, ligands, or mutant entries. Not run.
15–17. Partial EGFR records from Yun and colleagues (PMID 17349580, PMC1939942; PMID 18227510, PMC2538882). L858R and G719S are recorded as mostly sensitization or mixed. L858R/T790M versus gefitinib is recorded as classic resistance without a paired ligand-bound crystal. No Km or Kd is stored, so the 2007 and 2008 numbers are not mixed. Cases 18–20 were referred to only as part of that partial group. Their mutation names were not given and are not invented.
Excluded. ABL1 T315I and HIV-1 protease D30N with nelfinavir. First-hand Ki/Kd tables were not opened, so no PMID, structure, or number is attached. They are not scored.

No verified substrate-bound pair is in the set.

### Evaluation protocol

The command `psf evaluate-mechanisms` loads the dataset and calls the same analysis service as the command-line and HTTP interfaces. A case runs only when it is marked runnable and both coordinate files are present under `examples/data/`. Otherwise the result fields stay null and a reason is stored. This run executed two cases: V82A on `examples/data/1sdt.cif` and `1sdv.cif`, and L90M on `1sdt.cif` and `1sdu.cif`. Chain A was used, which is the chain of the existing V82A example. The second protomer in the dimer was not scored separately. V82A was requested with the phenotype `drug_resistance`. L90M was not, because the literature phenotype for that assay is sensitization rather than resistance. The baseline still emits a drug-resistance hypothesis on a forward run. That hypothesis’s class is what the negative-control check reads.

Three primary summaries are computed inside each verification status:

- Exact class agreement. Defined only when the literature class is one of the four PSF classes and the case ran. It is true when the predicted class equals that label.
- Insufficient-evidence rate. Among completed runs in that status, the fraction whose predicted class is `insufficient_evidence`.
- Traceability. A completed report is consistent when every `supports`, `contradicts`, and `expected_evidence` identifier refers to a claim in the same report.

A fourth, separate check is used when the literature class is sensitization or a catalytic-efficiency change. Those labels are not PSF classes, so they are not entered in the exact-agreement denominator. The check asks only whether the run avoided asserting decreased ligand binding. Calling an insufficient class a success on that check would mean “did not assert decreased binding,” not “recognized sensitization.” In this run the L90M hypothesis was not insufficient, so that ambiguity does not apply.

ΔΔG root-mean-square error is not computed. External tools are probed once per evaluation. A missing binary is a skip, not a zero and not a PSF energy.

## Results

The numbers below are taken from `benchmarks/mechanism_note/results/run.json`, produced by `psf evaluate-mechanisms` in this repository. No other case was given a prediction.

**Table 1. Completed runs.**

| Case | Status | Literature class | Predicted class | What supported the prediction |
| --- | --- | --- | --- | --- |
| V82A / MK1, 1SDT vs 1SDV | verified | decreased ligand binding | decreased ligand binding | Computed nearest-distance delta +0.315 Å (increase), contact-state delta −1 (contact lost), hydrophobic-contact count delta −4, local interaction-score delta +1.0 `local_score_units`, and the observed directional label tied to PMID 15066177. The local score is not a free energy. The directional label’s stored value is 1.0, a direction flag, not the 3.3-fold Ki. |
| L90M / MK1, 1SDT vs 1SDU | partial | sensitization (relative Ki 0.16) | decreased ligand binding | Computed nearest-distance delta +0.222 Å (increase) only. |

Exact class agreement on verified cases: 1/1. The denominator is one case, V82A. That rate is a check that the flagship example receives the class the literature record supports. It is not an estimate of accuracy on other proteins or other mutations.

Insufficient-evidence rate: 0/1 on the verified run and 0/1 on the partial run. The program did not abstain on either completed case.

Traceability: 1/1 verified and 1/1 partial. Both reports’ support, contradiction, and expected-evidence links resolved inside the report.

Negative control, partial status only: 0/1. L90M was labeled decreased ligand binding. The literature class for that assay is sensitization, a relative Ki of 0.16, which is a decrease in Ki rather than weaker binding. The failure is specific. The taxonomy has no sensitization class, and a computed increase in nearest heavy-atom distance is treated as evidence of weaker ligand binding. One distance change was sufficient for the class. The result does not say that 1SDU is the wrong entry. It says the rule fired on a geometric increase and did not consult the assay direction, which is appropriate only because the assay number is a benchmark label and not an input the reasoner is supposed to rediscover. The disagreement stands.

Verified records left blank: the six Shen et al. (2010) rows (cases 3–8), including the catalytic-efficiency control. Partial records left blank: the Liu et al. (2008) series and the three EGFR records. Excluded records: ABL1 T315I and D30N–nelfinavir, both unrun. Blank fields are null in the results file. They are not zeros.

External contrast: FoldX, Rosetta, PremPLI, and mCSM-lig were each reported not installed and not invoked. No affinity number from those tools appears in the results. No ΔΔG RMSE is reported.

`calibration_status` on both completed reports is `heuristic`.

## Limitations

The verified exact-agreement denominator is a single mutation. A pass on V82A does not transfer to the Shen series, to EGFR, or to L90M. The L90M result is a documented miss relative to the sensitization label.

Absolute Ki values and assay conditions for PMID 15066177 remain pending. The relative folds 3.3 and 0.16 are the values the hand-checked note allows. They were not replaced with numbers from secondary reviews.

Mutant PDB identifiers for the Shen amprenavir pairs were not in the note, so those verified cases were not run even though 3NU3 is present locally. Inventing the mutant entries would have mixed an unverified structure assignment into a verified literature fact. The Liu series was not expanded into six mutations for the same reason. EGFR Km and Kd values from 2007 and from 2008 were not copied into one table.

There is no substrate-bound complex in the scored set, so increased substrate binding was neither supported nor tested. Indirect and distal tags were not a scored endpoint of this benchmark. Confidence bins are uncalibrated. The local interaction score is not a binding free energy, and neither is an external predictor output when one is later attached.

The baseline rules can assign decreased ligand binding from a single computed distance increase. The L90M case shows the cost of that rule. Changing the rule would be a new scientific claim and was not done in order to improve the table.

## Availability

Source code, the dataset, the results file, and this manuscript are in the PSF-Reasoner repository: https://github.com/wqbwshady-alt/PSF-Reasoner

- Dataset and status rules: `benchmarks/mechanism_note/`
- Results of the run reported above: `benchmarks/mechanism_note/results/run.json`
- Evaluation command: `psf evaluate-mechanisms`
- This manuscript: `paper/manuscript.md`

The package is released under the MIT license stated in the repository. No new clinical or biochemical measurement was generated for this note.

## References

Alford RF, et al. The Rosetta all-atom energy function for macromolecular modeling and design. *J Chem Theory Comput.* 2017;13(6):3031–3048. doi:10.1021/acs.jctc.7b00125

Cheng L, Zheng K, Huang W, Chen HF, Yu Z. Probing physical intuition in large language models through partner-dependent mutation prediction. *bioRxiv.* 2026. doi:10.64898/2026.10.09.757856

Guerin N, Feichtner A, Stefan E, Kaserer T, Donald BR. Resistor: an algorithm for predicting resistance mutations using Pareto optimization over multistate protein design and mutational signatures. *Cell Systems.* 2022;13(10):830–843.e3. doi:10.1016/j.cels.2022.09.003

Liu et al. ProteinReasoner: a multi-modal protein language model with chain-of-thought reasoning for efficient protein design. Also circulated as “Modality-chain reasoning enables multimodal protein modelling and design.” *bioRxiv.* 2025. doi:10.1101/2025.07.21.665832

Lv L, Liu Y, Gao Y, Yuan L, Tian Y. RipplePLM: structural and property decoupling for protein mutation effect generation. arXiv:2610.01891. 2026.

Pires DEV, Blundell TL, Ascher DB. mCSM-lig: quantifying the effects of mutations on protein-small molecule affinity in genetic disease and emergence of drug resistance. *Sci Rep.* 2016;6:29575. doi:10.1038/srep29575

Schymkowitz J, Borg J, Stricher F, Nys R, Rousseau F, Serrano L. The FoldX web server: an online force field. *Nucleic Acids Res.* 2005;33(Web Server issue):W382–W388. doi:10.1093/nar/gki387

Sun T, Chen Y, Wen Y, Zhu Z, Li M. PremPLI: a machine learning model for predicting the effects of missense mutations on protein-ligand interactions. *Commun Biol.* 2021;4:1311. doi:10.1038/s42003-021-02826-3

The V82A and L90M relative Ki values used as labels are those named in the hand-checked benchmark note for PMID 15066177 (Mahalingam et al., *Eur J Biochem.* 2004;271:1516–1524). Absolute Ki values from that paper were not opened and are not cited as numbers here. Shen et al. 2010, Liu et al. 2008, and Yun et al. 2007/2008 are cited in the benchmark by the PMIDs and PMC identifiers recorded in `cases.json`; this manuscript does not add measurements from those papers beyond that record.
