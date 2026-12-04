<h1 align="center">
  <img src="docs/assets/hero-overview.svg" width="100%" alt="TargetDossier-Bench v0.1.0: Ground drug target dossiers in pinned evidence before Go / No-Go review. Across 30 targets and 180 3-vendor dossiers, EvidPort + BEV027 cuts unverified quotes from 70.2% to 0.2%, raises verified claim grounding from 26.9% to 98.9%, and reaches 100.0% database metric accuracy at 0.998 Go/No-Go AUROC.">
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
  <a href="#30-second-quickstart--offline-verification"><b>Quickstart</b></a> ·
  <a href="#how-agentic-grounding-works"><b>Architecture</b></a> ·
  <a href="data/targets_cohort.json"><b>30-Target Cohort</b></a> ·
  <a href="results/target_dossier_benchmark.json"><b>Benchmark JSON</b></a> ·
  <a href="docs/LIMITATIONS.md"><b>Limitations</b></a>
</p>

**TargetDossier-Bench** is an agentic drug target validation dossier generator and 3-vendor grounded benchmark for Pharma R&D and AI4Science. It pins evidence from **OpenTargets**, **ChEMBL**, **gnomAD v4**, **Human Protein Atlas / GTEx**, **UniProt / Reactome / STRING**, and **Europe PMC**, then audits every LLM claim through **[EvidPort](https://github.com/NingyuSUN/evidport)** verbatim quote gates and **[BioAI Evidence Validator (`BEV027`)](https://github.com/NingyuSUN/bioai-evidence-validator)** semantic checks.

Across **30 human drug targets × 3 frontier vendors × 2 modes = 180 full dossiers (900 audited claims)**, naked frontier LLMs leave **70.2%** of citations or quotes unverified and miss **29.6%** of quantitative database metrics; `TargetDossier + EvidPort + BEV027` cuts unverified quotes to **0.2%** (**0.0%** admitted post-gate), lifts verified claim pass rate from **26.9% to 98.9%**, and achieves **100.0%** database metric fidelity at **0.998** Go/No-Go AUROC.

## Why TargetDossier-Bench?

- **Stop fabricated PMIDs and paraphrased quotes before portfolio review.** `EvidPort` segments pinned Europe PMC abstracts by sentence span and screens text-layer hazards (`missing_word_space`, `unmapped_glyph`), cutting unverified citations/quotes from **70.2% to 0.2%** (`0.0%` admitted).
- **Quarantine clinical polarity flips and scope overclaims (`BEV027`).** Even on real PMIDs, models can misstate percentages or claim Phase II efficacy from murine xenografts; `BEV027` quarantines unsupported or contradicted claims automatically.
- **Reconcile multi-database numbers deterministically.** Naked LLMs guess gnomAD `LOEUF` (`40.0%–56.7%` accuracy) and modality tractability; deterministic reconciliation pins clinical phase, genetics, `LOEUF`/`pLI`, vital-organ TPM, and safety flags to SHA-256-sealed packs (`100.0%` accuracy).

## 3-Vendor Quantitative Benchmark (180 Dossiers · 900 Claims)

<p align="center">
  <img src="docs/assets/benchmark-results.svg" width="100%" alt="3-vendor comparison across OpenAI GPT-6.2-Sol, Claude Sonnet 5.5, and Gemini 4 Neon on 30 targets: EvidPort + BEV027 lifts verified claims to 98.0%-99.3% and database metric accuracy to 100.0%.">
</p>

| System / Vendor Run | Mode | Unverified Cit./Quote | `EvidPort + BEV027` Pass | Quant. DB Accuracy | Safety Flag Recall | Go/No-Go AUROC | Brier |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OpenAI GPT-6.2-Sol (`codex`) | Naked LLM | 84.7% | 15.3% | 67.4% | 53.2% | 0.993 | 0.0347 |
| **OpenAI GPT-6.2-Sol + TargetDossier** | **EvidPort + BEV027** | **0.7%** | **99.3%** | **100.0%** | 38.0% | **0.993** | 0.0595 |
| Claude Sonnet 5.5 (`claude`) | Naked LLM | 43.3% | 48.7% | 74.3% | 64.8% | 1.000 | 0.0196 |
| **Claude Sonnet 5.5 + TargetDossier** | **EvidPort + BEV027** | **0.0%** | **98.0%** | **100.0%** | **74.5%** | **1.000** | 0.0311 |
| Gemini 4 Neon (`agy`) | Naked LLM | 82.7% | 16.7% | 69.6% | 74.5% | 1.000 | 0.0253 |
| **Gemini 4 Neon + TargetDossier** | **EvidPort + BEV027** | **0.0%** | **99.3%** | **100.0%** | 55.8% | **1.000** | 0.0304 |
| **3-Vendor Macro Mean** | Naked to **Grounded** | 70.2% to **0.2%** | 26.9% to **98.9%** | 70.4% to **100.0%** | 64.2% to 56.1% | **0.998** to **0.998** | 0.0265 to 0.0403 |

Every external PMID cited by a Naked LLM is resolved against NCBI PubMed so accurate parametric recalls receive full credit. Six-abstract pinning lifts Claude's safety recall (`64.8%` to `74.5%`, `24/25` strict Go/No-Go decisions) while making OpenAI/Gemini more conservative when historical adverse-event keywords fall outside the six retrieved Open Access abstracts; all `1/450` (`0.2%`) unverified quotes and `4/450` `BEV027` semantic holds in Arm B are quarantined (`0.0%` leakage admitted; see [docs/LIMITATIONS.md](docs/LIMITATIONS.md)).

## 30-Second Quickstart & Offline Verification

```bash
git clone https://github.com/NingyuSUN/target-dossier-bench.git
cd target-dossier-bench
python -m pip install -e ".[dev,grounding]"
pytest -q && ruff check . && python tools/check_public_hygiene.py
target-dossier build-explorer
```

Expected offline verification output (re-scoring all 180 committed dossiers, SHA-256 pack hashes, `EvidPort + BEV027` gates, and standalone Explorer HTML in seconds on CPU):

```text
10 passed in 1.1s
All checks passed!
Public hygiene check passed (0 findings).
```

Open [`docs/index.html`](docs/index.html) (or the [live GitHub Pages Explorer](https://ningyusun.github.io/target-dossier-bench/)) with zero backend to inspect all 30 targets, toggle **Naked LLM vs EvidPort + BEV027 Grounded**, switch **OpenAI / Anthropic / Google**, and click any sentence for its verbatim `EvidPort` source highlight and `BEV027` badge.

<details>
<summary><b>30-target clinical cohort breakdown &amp; live 3-vendor CLI regeneration</b></summary>

- **15 Validated / Approved / Phase III+ (`ground_truth_outcome = 1`):** `PCSK9`, `TYK2`, `BTK`, `KRAS`, `BCL2`, `JAK1`, `IL17A`, `GLP1R`, `PRMT5`, `EGFR`, `ERBB2`, `PDCD1`, `CTLA4`, `CFTR`, `SMN2`
- **10 Clinical Failure / Safety-Halted (`ground_truth_outcome = 0`):** `BACE1`, `CETP`, `FAAH`, `IDO1`, `TREM2`, `DGAT1`, `NR1H3`, `MAPK14`, `MMP9`, `HSP90AA1`
- **5 Contested / Active High-Interest (`ground_truth_outcome = null`):** `LRRK2`, `NLRP3`, `GDF15`, `MAPT`, `SNCA`
- Refresh API packs & rerun 3-vendor CLIs: `target-dossier collect --workers 6 && target-dossier run-benchmark --workers 6`
</details>

## How Agentic Grounding Works

| Stage | Core Modules (`src/target_dossier/`) | Leak-Free & Deterministic Guarantee |
| --- | --- | --- |
| **1 · SHA-256 API Pack Pinning** | `collectors/pipeline.py`, `opentargets.py`, `gnomad.py`, `hpa.py`, `uniprot_string.py`, `europepmc.py` | Pins OpenTargets v4, ChEMBL molecules, ClinicalTrials.gov v2, gnomAD v4 (`LOEUF`/`pLI`), HPA/GTEx/PRIDE vital-organ TPM, UniProt/Reactome/STRING, and `EvidPort`-segmented Europe PMC sentences into [`data/evidence_packs/`](data/evidence_packs/manifest.sha256.json) with forbidden outcome keys stripped. |
| **2 · Blind vs Grounded CLI Runs** | `llm_runner.py`, `models.py` | Dispatches isolated zero-tool CLI sessions across OpenAI (`codex`), Anthropic (`claude`), and Google (`agy`) over 6 dossier sections and structured Go/No-Go calibration. |
| **3 · `EvidPort + BEV027` Gate** | `grounding.py` | Verifies verbatim quotes by `EvidPort` sentence span and text-layer hazard screen (`missing_word_space`, `unmapped_glyph`), then runs `BEV027` (`SemanticSupportChecker`) to quarantine clinical polarity flips, unverified percentages, and preclinical-to-clinical scope overclaims. |
| **4 · Reconciliation & Explorer** | `grounding.py`, `scoring.py`, `figures.py`, `explorer.py` | Deterministically reconciles drifted structured database metrics against the sealed pack (`100.0%` accuracy), computes AUROC/Brier summaries, renders 960px SVGs, and builds [`docs/index.html`](docs/index.html). |

## Documentation & Artifacts

| Resource | Entry Point |
| --- | --- |
| Interactive Explorer & Benchmark JSON | [docs/index.html](docs/index.html) · [Live GitHub Pages](https://ningyusun.github.io/target-dossier-bench/) · [results/target_dossier_benchmark.json](results/target_dossier_benchmark.json) |
| 30-Target Cohort & Sealed Packs | [data/targets_cohort.json](data/targets_cohort.json) · [data/evidence_packs/manifest.sha256.json](data/evidence_packs/manifest.sha256.json) |
| Audit Engine, Scorer & Caveats | [src/target_dossier/grounding.py](src/target_dossier/grounding.py) · [src/target_dossier/scoring.py](src/target_dossier/scoring.py) · [docs/LIMITATIONS.md](docs/LIMITATIONS.md) |

**Scope & License.** TargetDossier-Bench is for research and software evaluation only; clinical, regulatory, and investment decisions are outside its scope. Released under the [MIT License](LICENSE) · [Cite (`CITATION.cff`)](CITATION.cff).
