# PSF-Reasoner: evidence-gated mechanism labels for protein–ligand mutations

Zeng Bowen (曾博文)

Affiliation: Shandong University (山东大学). Department, email, and funding are left blank for the author to complete. None are invented here.

This is a methods and software note. It has not been submitted. It is not a claim that the program predicts binding affinity in general.

## Abstract

PSF-Reasoner links a protein mutation to structural evidence, a mechanism, and a functional hypothesis, and it can run the same chain in reverse from a phenotype. Evidence is marked observed, computed, inferred, or required. A resistance label is assigned only from computed or observed evidence, or left insufficient. Numeric confidence stays an uncalibrated heuristic. Local interaction scores and external predictor outputs are not binding free energies.

The scored set is a hand-checked collection of 20 cases plus two excluded records. It does not restore a withdrawn 118-case file. Verified and partial cases are scored separately. On seven verified runs, exact agreement with a decreased-ligand-binding label was 3/6. The L90M amprenavir control, whose relative Ki is 1 and whose class is a catalytic-efficiency change, was not labeled decreased ligand binding. On the partial split, exact agreement was 2/7. L90M with indinavir, a sensitization control (relative Ki 0.16), was still labeled decreased ligand binding because the nearest heavy-atom distance increased by 0.222 Å. An unpaired L858R/T790M gefitinib question, which has no double-mutant crystal, was labeled insufficient. FoldX, Rosetta, PremPLI, and mCSM-lig were not installed and contributed no scores. Absolute Ki values for the 2004 indinavir paper remain pending.

## Introduction

A change in inhibitor affinity can come from weaker drug binding, stronger binding of the physiological ligand, or a conformational or stability change. Those hypotheses imply different measurements. A ΔΔG does not name which one is operating, and a score from one coordinate model is not an assay.

PSF-Reasoner keeps the distinction explicit. The user supplies a reference structure, an optional mutant structure, a ligand code, a mutation, and an optional phenotype. The report’s claims point at the evidence that supports or contradicts them. The flagship example is HIV-1 protease V82A with indinavir (PDB ligand MK1; 1SDT and 1SDV).

This note asks a narrow question: when the literature class is one the program can state, does the stated class match, does the program abstain, and do the claim links resolve? The answer is tied to this set. A rate of 3/6 on the verified decreased-binding cases is not a general accuracy.

A 118-case “golden set” previously shipped with the repository was withdrawn after an audit found wrong PMIDs and fabricated fillers (`docs/EVIDENCE-REVIEW.md`, 10 September 2026). Those rows are not used.

## Related work

PremPLI (Sun et al., 2021), mCSM-lig (Pires et al., 2016), FoldX (Schymkowitz et al., 2005), and Rosetta’s all-atom energy function (Alford et al., 2017) estimate physical or statistical energy changes. PSF-Reasoner registers them as external tools. In this run none was installed. A missing tool is skipped. A supplied result would remain that tool’s number, with `counts_as_psf_binding_free_energy` fixed to false.

RESISTOR, in OSPREY, separates weaker drug binding from stronger endogenous-ligand binding and expects a structure of each complex (Guerin et al., 2022). The program uses that split as four labels: decreased ligand binding, increased substrate binding, conformational or stability change, and insufficient evidence. It does not run K* or Pareto optimisation. This set contains no verified substrate-bound pair, so increased substrate binding is not tested. “Mildly decreased” in the source papers is stored as decreased ligand binding together with the fold. No fifth class was added.

Cheng et al. (2026) and RipplePLM (Lv et al., 2026) separate contact-neighborhood effects from distal or indirect ones. The report tags mechanisms that way and warns when an indirect tag comes from a static structure. Those tags are not an endpoint of the table below.

Liu et al. (bioRxiv, 2025, doi:10.1101/2025.07.21.665832) describe a multimodal protein language model. One title of that preprint is ProteinReasoner. That system is not this one. The shared word “reasoner” is a name collision.

## Methods

### What the program returns

Coordinates are read from the supplied PDB or mmCIF file. The program computes distances, contacts, typed interactions, a ligand-shell geometry proxy, solvent-accessible surface area, and a local interaction score. The score’s unit is `local_score_units`. A positive mutant-minus-reference delta means a less favorable local score. It is not a kcal/mol free energy.

Claims have stable identifiers and `supports` or `contradicts` links. Reverse candidates also name the evidence they still need. This evaluation used the baseline rules, not a language model. `calibration_status` is `heuristic`. The workbench labels its high, middle, and low bins as uncalibrated.

A resistance class requires computed or observed evidence. An inferred side-chain-size prior does not qualify, and neither does a “required” prediction. Decreased ligand binding is used when a contact is lost, a nearest heavy-atom distance increases, a typed contact count falls, the local score becomes less favorable, or an observed directional label already in the repository says so. Conformational or stability change is used when geometry, exposure, or pocket-network evidence changes and that contact evidence does not. The rules were not retuned after these runs.

Two implementation bugs were fixed because they blocked or fabricated a comparison, not because a threshold was failing a control. Chain mapping aborted when one structure had an extra protein chain, because the empty chain name violated the schema. One-sided chains are now recorded as an issue and are not mapped. The local modeler relabelled any residue after deleting atoms, including T790M, which cannot be made by truncation. It now refuses when target side-chain atoms are missing. V82A, a real truncation, still models. Case 2 was not altered by either fix.

### Benchmark

The file is `benchmarks/mechanism_note/cases.json`. Statuses are not mixed.

Verified. Case 1: V82A / indinavir (MK1), 1SDT (1.30 Å) versus 1SDV (1.40 Å), PMID 15066177, relative Ki 3.3 (abstract). Absolute Ki and assay conditions are pending. Class: decreased ligand binding. Stabilisation background Q7K, L33I, L63I, C67A, C95A. Chain A is 1–99 and chain B is 101–199. The run scores chain A only. Cases 3–8: Shen et al. 2010, PMID 20695887 / PMC2975871, amprenavir (ligand 478), wild type 3NU3 (1.02 Å), wild-type Ki 0.15±0.04 nM. Assay, from Table I: the p2/NC substrate Abz-Thr-Ile-Nle-p-nitro-Phe-Gln-Arg-NH2, 100 mM MES, pH 5.6, 400 mM NaCl, 1 mM EDTA, 5% glycerol. Same background. Pairs: V32I, 3NU4 (1.20 Å), Ki 1.5±0.2 nM, relative Ki 10, relative kcat/Km 0.3; I50V, 3NU5 (1.29 Å), Ki 4.5±0.6 nM, relative Ki 30, relative kcat/Km 0.1; I54M, 3NU6 (1.16 Å), Ki 0.50±0.06 nM, relative Ki 3, relative kcat/Km 1.1, mild; I54V, 3NUJ (1.50 Å), Ki 0.41±0.05 nM, relative Ki 3, relative kcat/Km 0.5, mild; I84V, 3NU9 (1.85 Å), Ki 0.9±0.2 nM, relative Ki 6, relative kcat/Km 0.7; L90M, 3NUO (1.35 Å), Ki 0.16±0.01 nM, relative Ki 1, relative kcat/Km 11.2 on p2/NC and about 3-fold on MA/CA. Cases 3–7 are decreased ligand binding. Case 8 is a catalytic-efficiency control, not an inhibitor-binding decrease. In 3NU6, chain B is numbered 1–99 rather than 101–199. Chain A was scored. Chain B was not treated as a second case.

Partial. Case 2: L90M / indinavir, 1SDT versus 1SDU (1.25 Å), same paper, relative Ki 0.16. That is sensitization in this assay, not clinical resistance. Absolute Ki is pending. Cases 9–14: Liu et al. 2008, PMID 18597780 / PMC2754059. Ki values are from that paper. Wild-type coordinates are earlier depositions, so the cases stay partial. Substrate and buffer match the amprenavir series. Darunavir (ligand 017), wild type 2IEN (1.30 Å), wild-type Ki 0.58±0.10 nM: G48V, 3CYW (1.40 Å), Ki 17±2 nM, relative Ki 29 (the table value, not the text’s ~30); I54V, 3D20 (1.05 Å), Ki 5±1 nM, relative Ki 8, relative kcat/Km 0.4; I54M, 3D1Z (1.30 Å), Ki 1.6±0.1 nM, relative Ki 3, relative kcat/Km 1.0. There is no G48V–saquinavir crystal in this set. Saquinavir (ligand ROC), wild type 3OXC (1.16 Å; replaces obsolete 2NMW), wild-type Ki 0.42±0.07 nM: I50V, 3CYX (1.20 Å), Ki 10±1 nM, relative Ki 24; I54V, 3D1Y (1.05 Å), Ki 6±1 nM, relative Ki 15; I54M, 3D1X (1.05 Å), Ki 2.2±0.3 nM, relative Ki 5. The same table’s I50V–darunavir Ki 18±1 nM (relative 31) has no structure pair here and was not run.

Cases 15–19 are EGFR pairs from Yun and colleagues and stay partial because of resolution and, for case 19, a 2007 coordinate file used with a 2008 table. 2007 and 2008 Km or Kd values are never combined. 2007, PMID 17349580 / PMC1939942, Table 3: L858R / gefitinib (IRE), 2ITY (3.42 Å) versus 2ITZ (2.80 Å), Kd 53.5±1.8 nM versus 2.6±0.2 nM, sensitization; G719S / gefitinib, 2ITY versus 2ITO (3.25 Å), Kd 123.6±5.9 nM versus wild-type 53.5 nM, and Km(ATP) 94.7±1.8 versus 6.9±0.9 μM, mixed, with no single resistance class assigned in the benchmark; L858R / AEE788, 2J6M (3.10 Å) versus 2ITT (2.73 Å), Kd 10.9±3.3 nM versus 1.7±0.4 nM, sensitization, without the 2008 wild-type Kd; G719S / AEE788, 2J6M versus 2ITP (2.74 Å), Kd 11.3±1.5 nM versus 10.9±3.3 nM, essentially unchanged, Km(ATP) still elevated. The numeric Km for that ligand was not in the hand-checked note and is not filled in. 2008, PMID 18227510 / PMC2538882, Table 1: T790M / AEE788, 2J6M versus 2JIU (3.05 Å), Kd 5.3±0.3 nM versus 27.6±0.7 nM, decreased AEE788 binding. The same table’s gefitinib Kd is tighter for T790M (4.6±0.1 versus 35.3±0.4 nM). There is no T790M–gefitinib crystal, and gefitinib is not described here as sterically blocked.

Case 20 is partial and is not a paired-structure run. The comparison is L858R/T790M versus L858R for gefitinib, not versus wild type. No ligand-bound crystal of the double mutant is used. 2ITZ (L858R with gefitinib) is the reference. It is not paired with 2JIT or 2JIU. 2008 Table 1: gefitinib Kd 2.4±0.1 nM for L858R versus 10.9±0.6 nM for the double mutant. Table 2 Km(ATP) is recorded as written, 148±4 μM versus 8.4±0.3 μM, without reassigning which value belongs to which protein. The 2007 L858R Km(ATP) of 31.5 μM is not used. The literature mechanism is restored ATP affinity, not steric block. The probe asks whether a single reference structure is enough for a drug-complex class. Automatic mutant modelling is the ordinary product path, but after the truncation fix it does not build T790M.

Excluded. ABL1 T315I and HIV-1 protease D30N with nelfinavir. First-hand tables were not opened. No PMID or Ki is stored. They are not scored.

### Protocol

`psf evaluate-mechanisms` calls the same analysis service as the command line. A paired case runs only when both files are under `examples/data/`. Chain A is requested. Results are written to `benchmarks/mechanism_note/results/run.json`. This manuscript uses that file.

Exact agreement is the fraction of completed runs, inside one verification status, whose literature class is one of the four program classes and whose predicted class matches. Decreased-binding cases are the denominator. Catalytic-efficiency, sensitization, and “not a simple binding decrease” are a separate negative control: success means the program did not say decreased ligand binding. That is not recognition of catalysis or of sensitization. The mixed gefitinib/G719S case is in neither denominator. Case 20 is scored only as an unpaired insufficient-evidence probe. Verified and partial rates are not added together. ΔΔG RMSE is not computed.

## Results

All 20 analysis cases ran. Both excluded records stayed blank. No external tool ran.

**Verified split.** Exact agreement on decreased ligand binding: 3/6. The matches are V82A (contact lost, nearest distance +0.315 Å, hydrophobic contacts −4, local score +1.0), I50V/amprenavir (contact lost, nearest distance +0.275 Å), and I84V/amprenavir (contact lost, nearest distance +0.306 Å). V32I, I54M, and I54V were labeled conformational or stability change. Their supporting evidence was surface area and ligand-shell volume, not a lost contact. The program did not abstain: the insufficient-evidence rate on the seven verified runs is 0/7. Traceability was 7/7.

Case 8, the verified L90M amprenavir control, was labeled conformational or stability change (surface area and shell volume), not decreased ligand binding. The negative control is 1/1. The mutation name L90M was not itself the label. The program also has no catalytic-efficiency class, so the pass only means it did not claim weaker inhibitor binding. Relative Ki is 1 and relative kcat/Km on p2/NC is 11.2.

**Partial split, reported separately.** Exact agreement: 2/7. The matches are I50V/saquinavir (nearest distance +0.159 Å) and T790M/AEE788 (nearest distance +0.806 Å and three fewer hydrophobic contacts). G48V, both I54V pairs, and both I54M pairs were labeled conformational or stability change. This 2/7 is not part of the verified 3/6.

The sensitization and non-decrease controls were 1/4. G719S/AEE788 avoided decreased ligand binding. The three failures were L90M/indinavir, L858R/gefitinib, and L858R/AEE788. Each failure is a nearest-distance increase treated as weaker binding: +0.222 Å, +0.174 Å, and +0.347 Å. For L90M/indinavir the assay relative Ki is 0.16, which is tighter binding. The 2004 abstract describes an added interaction near Met90. The rule does not look for that new contact. A larger nearest distance is enough, and the class stays decreased ligand binding. The threshold was not changed to hide this.

G719S/gefitinib is the mixed case. The program said conformational or stability change. The benchmark does not score that sentence against a single resistance class. Both literature facts stand: inhibitor Kd 123.6±5.9 nM versus wild-type 53.5 nM, and Km(ATP) 94.7±1.8 versus 6.9±0.9 μM.

Case 20, with no double-mutant gefitinib crystal and no truncation model, was insufficient evidence. The unpaired probe is 1/1. That single abstention is also why the partial insufficient-evidence rate is 1/13. Traceability on the partial runs was 13/13.

FoldX, Rosetta, PremPLI, and mCSM-lig were not installed. No affinity number from them is in the results file. Every completed report has `calibration_status` heuristic.

## Limitations

The verified decreased-binding denominator is six mutations of one enzyme with one assay series plus the indinavir flagship. Three of the six were called conformational instead. That is the result. It is not an accuracy to quote without the denominator, and it is not improved by pooling the partial 2/7.

L90M/indinavir remains a miss. A 0.222 Å increase in nearest distance disagreed with a tighter Ki. The rule is coarse, and it was left coarse.

Absolute Ki and the assay conditions for PMID 15066177 are still pending. The relative folds 3.3 and 0.16 are the values the note allows.

Case 8 was not identified as a catalytic-efficiency change. The label set has no such class. Increased substrate binding was not tested. Mild folds of 3 were scored as the same class as a fold of 30. EGFR cases are partial because of resolution and, for T790M/AEE788, a 2007 wild-type coordinate file beside a 2008 Kd. Case 20’s Km pair is stored in the order written and was not interpreted further.

Confidence is uncalibrated. The local score is not a binding free energy.

## Availability

Code, structures, the dataset, the results file, and this manuscript are in https://github.com/wqbwshady-alt/PSF-Reasoner on branch `cursor/psf-mechanism-taxonomy-dcf3` (pull request 6).

- Dataset: `benchmarks/mechanism_note/cases.json`
- Results reported here: `benchmarks/mechanism_note/results/run.json`
- Command: `psf evaluate-mechanisms`
- Manuscript: `paper/manuscript.md`

The package states an MIT license. No new biochemical measurement was made for this note. Department, email, and funding at Shandong University are not filled in.

## References

Alford RF, et al. The Rosetta all-atom energy function for macromolecular modeling and design. *J Chem Theory Comput.* 2017;13(6):3031–3048. doi:10.1021/acs.jctc.7b00125

Cheng L, Zheng K, Huang W, Chen HF, Yu Z. Probing physical intuition in large language models through partner-dependent mutation prediction. *bioRxiv.* 2026. doi:10.64898/2026.10.09.757856

Guerin N, Feichtner A, Stefan E, Kaserer T, Donald BR. Resistor: an algorithm for predicting resistance mutations using Pareto optimization over multistate protein design and mutational signatures. *Cell Systems.* 2022;13(10):830–843.e3. doi:10.1016/j.cels.2022.09.003

Liu et al. ProteinReasoner: a multi-modal protein language model with chain-of-thought reasoning for efficient protein design. Also circulated as “Modality-chain reasoning enables multimodal protein modelling and design.” *bioRxiv.* 2025. doi:10.1101/2025.07.21.665832

Lv L, Liu Y, Gao Y, Yuan L, Tian Y. RipplePLM: structural and property decoupling for protein mutation effect generation. arXiv:2610.01891. 2026.

Pires DEV, Blundell TL, Ascher DB. mCSM-lig: quantifying the effects of mutations on protein-small molecule affinity in genetic disease and emergence of drug resistance. *Sci Rep.* 2016;6:29575. doi:10.1038/srep29575

Schymkowitz J, Borg J, Stricher F, Nys R, Rousseau F, Serrano L. The FoldX web server: an online force field. *Nucleic Acids Res.* 2005;33(Web Server issue):W382–W388. doi:10.1093/nar/gki387

Sun T, Chen Y, Wen Y, Zhu Z, Li M. PremPLI: a machine learning model for predicting the effects of missense mutations on protein-ligand interactions. *Commun Biol.* 2021;4:1311. doi:10.1038/s42003-021-02826-3

Relative Ki values for PMID 15066177 are the abstract folds named in the hand-checked note (Mahalingam et al., *Eur J Biochem.* 2004;271:1516–1524). Absolute Ki values from that paper were not opened. Shen et al. 2010, Liu et al. 2008, and Yun et al. 2007 and 2008 are cited by the PMIDs in `cases.json`. This note does not add measurements beyond that file.
