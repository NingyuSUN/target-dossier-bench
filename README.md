<h1 align="center">
  <img src="docs/assets/hero-overview.svg" width="100%" alt="TargetDossier-Bench v0.1.0: Ground drug target dossiers in pinned evidence before Go / No-Go review. Across 30 targets and 180 3-vendor dossiers, EvidPort + BEV027 cuts unverified quotes from 70.2% to 0.2%, raises verified claim grounding from 26.9% to 98.9%, and reaches 100.0% database metric accuracy.">
</h1>

<p align="center">
  <a href="https://github.com/NingyuSUN/target-dossier-bench/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/NingyuSUN/target-dossier-bench/ci.yml?branch=main&amp;label=CI&amp;style=flat-square&amp;labelColor=03522D" alt="CI status"></a>
  <a href="https://ningyusun.github.io/target-dossier-bench/"><img src="https://img.shields.io/badge/Explorer-GitHub_Pages-197A56?style=flat-square&amp;labelColor=212427" alt="Interactive Dossier Explorer"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%2B-197A56?style=flat-square&amp;labelColor=212427" alt="Python 3.11+"></a>
  <a href="results/target_dossier_benchmark.json"><img src="https://img.shields.io/badge/Dossiers-180_(3_Vendors)-03522D?style=flat-square&amp;labelColor=212427" alt="180 Dossiers"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-03522D?style=flat-square&amp;labelColor=212427" alt="MIT License"></a>
</p>

<p align="center">
  <a href="https://ningyusun.github.io/target-dossier-bench/"><b>Interactive Dossier Explorer</b></a> ·
  <a href="data/targets_cohort.json"><b>30-Target Cohort</b></a> ·
  <a href="results/target_dossier_benchmark.json"><b>Benchmark JSON</b></a> ·
  <a href="docs/LIMITATIONS.md"><b>Scope &amp; Limitations</b></a>
</p>

**TargetDossier-Bench** is an agentic drug target validation dossier generator and 3-vendor grounded benchmark for Pharma R&D and AI4Science. It pins live evidence from **OpenTargets**, **ChEMBL**, **gnomAD v4**, **Human Protein Atlas / GTEx**, **UniProt / Reactome / STRING**, and **Europe PMC**, then audits every LLM claim through **EvidPort** verbatim quote gates and **BioAI Evidence Validator (`BEV027`)** semantic checks.

Across **30 human drug targets × 3 frontier vendors × 2 modes = 180 full dossiers (900 audited claims)**, naked frontier LLMs leave **70.2%** of citations or quotes unverified and miss **29.6%** of quantitative database metrics; `TargetDossier + EvidPort + BEV027` cuts unverified quotes to **0.2%** (**0.0%** admitted post-gate), lifts verified claim pass rate from **26.9% to 98.9%**, and achieves **100.0%** database metric fidelity at **0.998** Go/No-Go AUROC.

## Why TargetDossier-Bench?

- **Eliminate fabricated PMIDs and paraphrased quotes.** Naked LLMs routinely invent plausible clinical sentences or cite off-topic PMIDs. `EvidPort` indexes every pinned Europe PMC abstract by sentence span (`sentence_span`, `align`, `evaluate_quote_gate`) and blocks unverified quotations before portfolio review.
- **Catch clinical polarity reversals and numeric drift (`BEV027`).** Even when a quote is real, a model can misstate percentages or claim efficacy on a trial stopped for futility. `BEV027` (`SemanticSupportChecker`) quarantines unsupported or contradicted claims (`5/450` remaining quote/semantic defects caught across grounded runs).
- **Reconcile multi-database numbers deterministically.** Naked models guess gnomAD `LOEUF` (`40.0%–56.7%` accuracy) and modality tractability. Deterministic reconciliation pins clinical phase, genetic association, `LOEUF`/`pLI`, vital-organ TPM, and safety flags to SHA-256-sealed API packs.

## 3-Vendor Quantitative Benchmark (180 Dossiers · 900 Claims)

<p align="center">
  <img src="docs/assets/benchmark-results.svg" width="100%" alt="3-vendor comparison across OpenAI GPT-6.2-Sol, Claude Sonnet 5.5, and Gemini 4 Neon on 30 targets: EvidPort + BEV027 lifts verified claims to 98.0%-99.3% and database metric accuracy to 100.0%.">
</p>

| System / Vendor Run | Mode | Unverified Cit./Quote ↓ | `EvidPort + BEV027` Pass ↑ | Quant. DB Accuracy ↑ | Safety Red-Flag Recall ↑ | Go/No-Go AUROC ↑ | Brier ↓ |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OpenAI GPT-6.2-Sol (`codex`) | Naked LLM | 84.7% | 15.3% | 67.4% | 53.2% | 0.993 | 0.0347 |
| **OpenAI GPT-6.2-Sol + TargetDossier** | **EvidPort + BEV027** | **0.7%** | **99.3%** | **100.0%** | 38.0% | **0.993** | 0.0595 |
| Claude Sonnet 5.5 (`claude`) | Naked LLM | 43.3% | 48.7% | 74.3% | 64.8% | 1.000 | 0.0196 |
| **Claude Sonnet 5.5 + TargetDossier** | **EvidPort + BEV027** | **0.0%** | **98.0%** | **100.0%** | **74.5%** | **1.000** | 0.0311 |
| Gemini 4 Neon (`agy`) | Naked LLM | 82.7% | 16.7% | 69.6% | 74.5% | 1.000 | 0.0253 |
| **Gemini 4 Neon + TargetDossier** | **EvidPort + BEV027** | **0.0%** | **99.3%** | **100.0%** | 55.8% | **1.000** | 0.0304 |
| **3-Vendor Macro Mean** | Naked → **Grounded** | 70.2% → **0.2%** | 26.9% → **98.9%** | 70.4% → **100.0%** | 64.2% → 56.1% | **0.998** → **0.998** | 0.0265 → 0.0403 |

*Methodological note:* Every external PMID cited by a Naked LLM is resolved against NCBI PubMed so accurate parametric recalls receive full credit. Strict six-abstract pinning lifts Claude's safety red-flag recall (`64.8% → 74.5%`, `24/25` strict Go/No-Go decisions) while making OpenAI and Gemini summaries more conservative when specific historical adverse-event keywords fall outside the six retrieved Open Access abstracts. All remaining `0.2%` (`1/450`) unverified quotes and `4/450` `BEV027` semantic holds in Arm B are quarantined (`0.0%` unverified leakage admitted).

## How Agentic Grounding Works

1. **Collect & SHA-256-Pin Evidence Packs.** Query OpenTargets Platform GraphQL v4, ChEMBL molecules, ClinicalTrials.gov v2, gnomAD v4 constraint, HPA/GTEx/PRIDE vital-organ expression, UniProt/Reactome/STRING, and Europe PMC abstracts into [`data/evidence_packs/`](data/evidence_packs/manifest.sha256.json) with zero ground-truth label leakage.
2. **Generate Blind vs Grounded Dossiers.** Run isolated zero-tool CLI sessions across OpenAI (`codex`), Anthropic (`claude`), and Google (`agy`) across Genetics, Tractability, Safety/Toxicity, Mechanism/Pathways, Competitive Clinical Landscape, and Portfolio Go/No-Go scoring.
3. **Verify Provenance & Semantics.** Validate every cited passage with `EvidPort` (`sentence_span`, `align`, `evaluate_quote_gate`) and check polarity, percentages, and preclinical-to-clinical scope with `BEV027`.
4. **Reconcile & Calibrate.** Deterministically repair drifted structured database metrics against the sealed pack, quarantine unsupported claims, and export auditable dossiers to [`docs/index.html`](docs/index.html).

## 30-Target Clinical Benchmark Cohort

Curated in [`data/targets_cohort.json`](data/targets_cohort.json) across Oncology, Immunology, Cardiometabolic, Neurodegeneration, and Rare Disease:

- **15 Validated / Approved / Phase III+ Targets:** `PCSK9`, `TYK2`, `BTK`, `KRAS`, `BCL2`, `JAK1`, `IL17A`, `GLP1R`, `PRMT5`, `EGFR`, `ERBB2`, `PDCD1`, `CTLA4`, `CFTR`, `SMN2`
- **10 Documented Clinical Failure / Safety-Halted Targets:** `BACE1`, `CETP`, `FAAH`, `IDO1`, `TREM2`, `DGAT1`, `NR1H3`, `MAPK14`, `MMP9`, `HSP90AA1`
- **5 Contested / Active High-Interest Targets:** `LRRK2`, `NLRP3`, `GDF15`, `MAPT`, `SNCA`

## 30-Second Quickstart & Offline Verification

```bash
git clone https://github.com/NingyuSUN/target-dossier-bench.git
cd target-dossier-bench
python -m pip install -e ".[dev,grounding]"
pytest -q
ruff check .
python tools/check_public_hygiene.py
target-dossier build-explorer
```

Open [`docs/index.html`](docs/index.html) in any browser (zero backend required) to explore all 30 targets, toggle **Naked LLM vs EvidPort + BEV027 Grounded**, switch **OpenAI / Anthropic / Google**, and click any sentence to inspect its **EvidPort** verbatim source block and **BEV027** badge. To refresh live API packs or re-run 3-vendor CLI generation:

```bash
target-dossier collect --workers 6
target-dossier run-benchmark --workers 6
```

## Repository Layout & Scope

| Path | Contents |
| --- | --- |
| [`data/targets_cohort.json`](data/targets_cohort.json) | 30-target clinical cohort metadata, verified Ensembl/UniProt/MONDO IDs, and ground-truth outcomes. |
| [`data/evidence_packs/`](data/evidence_packs/manifest.sha256.json) | 30 SHA-256-pinned multi-database evidence packs and cryptographic manifest. |
| [`src/target_dossier/`](src/target_dossier/grounding.py) | Collectors, 3-vendor CLI runner, `EvidPort + BEV027` audit engine, scorer, SVG renderer, and Explorer builder. |
| [`results/`](results/target_dossier_benchmark.json) | Quantitative 3-vendor benchmark summary JSON and all 180 audited dossiers (`audited_dossiers.jsonl`). |
| [`docs/index.html`](docs/index.html) | Standalone BCG-Green interactive Dossier Explorer for GitHub Pages. |
| [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) | Metric denominators, database mapping caveats, and benchmark limitations. |

TargetDossier-Bench is for research and software evaluation only; clinical, regulatory, and investment decisions are outside its scope. Released under the [MIT License](LICENSE) · [Cite this work](CITATION.cff).
