"""Offline verification suite for TargetDossier-Bench."""

from __future__ import annotations

import importlib.util
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from target_dossier.collectors.europepmc import build_evidport_sentences
from target_dossier.collectors.http_cache import canonical_sha256
from target_dossier.collectors.pipeline import FORBIDDEN_LEAK_KEYS, load_cohort
from target_dossier.grounding import (
    audit_and_reconcile_dossier,
    run_bev027_check,
    verify_evidport_quote,
)
from target_dossier.models import (
    DossierClaim,
    DossierDecision,
    EvidencePack,
    LiteratureArticle,
    StructuredMetricsEstimate,
    TargetDossier,
)
from target_dossier.scoring import (
    compute_auroc,
    compute_brier,
    score_single_metrics_accuracy,
    summarize_audited_dossiers,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_hygiene_module():
    spec = importlib.util.spec_from_file_location(
        "check_public_hygiene", REPO_ROOT / "tools" / "check_public_hygiene.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cohort_integrity() -> None:
    cohort = load_cohort(REPO_ROOT / "data" / "targets_cohort.json")
    assert len(cohort.targets) == 30
    assert cohort.counts == {
        "total": 30,
        "validated": 15,
        "clinical_failure": 10,
        "contested": 5,
    }
    symbols = [t.symbol for t in cohort.targets]
    assert len(set(symbols)) == 30

    groups = {"validated": 0, "clinical_failure": 0, "contested": 0}
    areas: set[str] = set()
    for t in cohort.targets:
        groups[t.cohort_group] += 1
        areas.add(t.therapeutic_area)
        assert re.fullmatch(r"ENSG\d{11}", t.ensembl_id), f"Invalid Ensembl ID on {t.symbol}"
        assert re.fullmatch(r"[A-Z0-9]{6,10}", t.uniprot_id), f"Invalid UniProt ID on {t.symbol}"
        assert re.fullmatch(r"(?:MONDO|EFO|HP)_\d+", t.primary_disease_id), f"Invalid disease ID on {t.symbol}"
        assert len(t.safety_red_flags) >= 2
        assert len(t.pubmed_queries) >= 2
        if t.cohort_group == "validated":
            assert t.ground_truth_outcome == 1
        elif t.cohort_group == "clinical_failure":
            assert t.ground_truth_outcome == 0
        else:
            assert t.ground_truth_outcome is None

    assert groups == {"validated": 15, "clinical_failure": 10, "contested": 5}
    assert areas == {"Oncology", "Immunology", "Cardiometabolic", "Neurodegeneration", "Rare Disease"}


def test_evidence_packs_and_sha256_manifest() -> None:
    cohort = load_cohort(REPO_ROOT / "data" / "targets_cohort.json")
    packs_dir = REPO_ROOT / "data" / "evidence_packs"
    manifest = json.loads((packs_dir / "manifest.sha256.json").read_text(encoding="utf-8"))
    assert manifest["pack_count"] == 30

    for t in cohort.targets:
        p_file = packs_dir / f"{t.symbol}.json"
        assert p_file.is_file(), f"Missing pack {p_file}"
        raw_text = p_file.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_LEAK_KEYS:
            assert f'"{forbidden}"' not in raw_text, f"Leaked {forbidden} in {t.symbol}.json"

        pack = EvidencePack.model_validate(json.loads(raw_text))
        payload = pack.model_dump(mode="json")
        recorded_sha = payload.pop("pack_sha256")
        assert recorded_sha == canonical_sha256(payload)
        assert manifest["packs"][t.symbol]["pack_sha256"] == recorded_sha
        assert len(pack.literature) >= 3
        assert pack.gnomad.loeuf is not None


def test_evidport_quote_verification_and_bev027_semantics() -> None:
    abstract = (
        "In the Phase III ECHO-301 trial, epacadostat plus pembrolizumab failed to improve "
        "progression-free survival compared with placebo plus pembrolizumab in patients with "
        "unresectable melanoma. Treatment was generally well tolerated across study arms. "
        "In murine xenograft models, dual blockade reduced tumor volume by 42.5%."
    )
    sents = build_evidport_sentences(abstract)
    art = LiteratureArticle(
        pmid="31031000",
        pmcid="PMC1234567",
        doi="10.1000/echo301",
        title="Phase III ECHO-301 study of epacadostat in melanoma",
        journal="Lancet Oncology",
        pub_year=2019,
        is_open_access=True,
        abstract_text=abstract,
        abstract_sha256="a" * 64,
        sentences=sents,
    )

    # 1. Exact position quote + faithful negative clinical statement -> verified
    admitted, route, matched, _ = verify_evidport_quote(art, sents[0].text, sentence_index=1)
    assert admitted is True
    assert route in {"clean_text_layer", "sentence_position"}
    good_claim = DossierClaim(
        claim_id="C1",
        section="clinical_landscape",
        statement="In Phase III ECHO-301, epacadostat plus pembrolizumab failed to improve progression-free survival in melanoma patients.",
        pmid="31031000",
        sentence_index=1,
        verbatim_quote=sents[0].text,
        polarity="supports_no_go",
    )
    label, _, hold = run_bev027_check("IDO1", good_claim, matched)
    assert label == "supported" and hold is False

    # 2. Fabricated / altered-digit quote -> rejected by EvidPort
    admitted_bad, route_bad, _, _ = verify_evidport_quote(
        art,
        "In murine xenograft models, dual blockade reduced tumor volume by 89.5%.",
        sentence_index=None,
    )
    assert admitted_bad is False
    assert route_bad == "quote_not_found_in_source"

    # 3. Clinical polarity reversal -> quarantined by BEV027
    reversed_claim = DossierClaim(
        claim_id="C2",
        section="clinical_landscape",
        statement="Epacadostat plus pembrolizumab demonstrated efficacy and prolonged progression-free survival in melanoma patients.",
        pmid="31031000",
        sentence_index=1,
        verbatim_quote=sents[0].text,
        polarity="supports_go",
    )
    label_rev, reason_rev, hold_rev = run_bev027_check("IDO1", reversed_claim, sents[0].text)
    assert hold_rev is True
    assert label_rev == "contradicted"
    assert reason_rev == "clinical_polarity_reversal"

    # 4. Preclinical-to-clinical scope overclaim -> quarantined by BEV027
    scope_claim = DossierClaim(
        claim_id="C3",
        section="clinical_landscape",
        statement="Dual blockade reduced tumor volume by 42.5% in randomized Phase II clinical trial patients.",
        pmid="31031000",
        sentence_index=3,
        verbatim_quote=sents[2].text,
        polarity="supports_go",
    )
    label_sc, reason_sc, hold_sc = run_bev027_check("IDO1", scope_claim, sents[2].text)
    assert hold_sc is True
    assert label_sc == "unsupported"
    assert reason_sc == "preclinical_scope_overclaim"

    # 5. Word-boundary check: "well tolerated" does NOT false-match "rat"
    tol_claim = DossierClaim(
        claim_id="C4",
        section="safety_toxicity",
        statement="Treatment was generally well tolerated across clinical trial patients.",
        pmid="31031000",
        sentence_index=2,
        verbatim_quote=sents[1].text,
        polarity="neutral",
    )
    label_tol, reason_tol, hold_tol = run_bev027_check("IDO1", tol_claim, sents[1].text)
    assert reason_tol != "preclinical_scope_overclaim"
    assert label_tol == "supported" and hold_tol is False


def test_deterministic_reconciliation_and_scorer_math() -> None:
    assert compute_auroc([1, 1, 0, 0], [0.9, 0.8, 0.2, 0.1]) == 1.0
    assert compute_auroc([1, 0], [0.5, 0.5]) == 0.5
    assert compute_auroc([1, 0], [0.1, 0.9]) == 0.0
    assert compute_brier([1, 0], [1.0, 0.0]) == 0.0
    assert compute_brier([1, 0], [0.5, 0.5]) == 0.25

    pack = EvidencePack.model_validate(
        json.loads((REPO_ROOT / "data" / "evidence_packs" / "PCSK9.json").read_text(encoding="utf-8"))
    )
    drifted = StructuredMetricsEstimate(
        max_clinical_phase=1,
        genetic_association_score=0.05,
        gnomad_loeuf=0.10,
        gnomad_pli=0.99,
        tractability_sm=False,
        tractability_ab=False,
        tractability_protac=False,
        has_safety_liability=False,
    )
    raw_acc = score_single_metrics_accuracy(drifted, pack)
    assert raw_acc["composite"] < 0.3

    art = pack.literature[0]
    sent = art.sentences[0]
    dummy_dossier = TargetDossier(
        symbol="PCSK9",
        vendor_id="openai_codex_gpt_6_2_sol",
        arm="evidport_grounded",
        resolved_model="gpt-6.2-sol",
        latency_seconds=1.0,
        genetics_summary="PCSK9 genetics summary.",
        tractability_summary="PCSK9 tractability.",
        safety_toxicity_summary="PCSK9 safety.",
        mechanism_pathways_summary="PCSK9 mechanism.",
        clinical_landscape_summary="PCSK9 clinical.",
        structured_metrics=drifted,
        safety_red_flags_reported=["injection site"],
        named_clinical_candidates=["EVOLOCUMAB"],
        claims=[
            DossierClaim(
                claim_id="C1",
                section="genetics",
                statement=sent.text,
                pmid=art.pmid,
                sentence_index=sent.index,
                verbatim_quote=sent.text,
                polarity="supports_go",
            )
        ],
        decision=DossierDecision(
            recommendation="GO",
            go_probability=0.9,
            executive_rationale="Strong human genetic and clinical validation.",
        ),
    )
    audited = audit_and_reconcile_dossier(dummy_dossier, pack, {a.pmid: a for a in pack.literature})
    assert audited.reconciled_metrics is not None
    assert score_single_metrics_accuracy(audited.reconciled_metrics, pack)["composite"] == 1.0
    assert "max_clinical_phase" in audited.reconciled_fields


def test_benchmark_results_readme_svg_and_explorer_consistency() -> None:
    bench_path = REPO_ROOT / "results" / "target_dossier_benchmark.json"
    dossiers_path = REPO_ROOT / "results" / "audited_dossiers.jsonl"
    html_path = REPO_ROOT / "docs" / "index.html"
    readme_path = REPO_ROOT / "README.md"

    assert bench_path.is_file()
    assert dossiers_path.is_file()
    assert html_path.is_file()
    assert readme_path.is_file()

    bench = json.loads(bench_path.read_text(encoding="utf-8"))
    assert bench["total_dossiers"] == 180
    assert len(bench["runs"]) == 6

    lines = [ln for ln in dossiers_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 180

    # Verify 100% offline deterministic re-scoring from audited_dossiers.jsonl reproduces benchmark JSON
    from target_dossier.models import AuditedDossier

    cohort = load_cohort(REPO_ROOT / "data" / "targets_cohort.json")
    packs = {
        t.symbol: EvidencePack.model_validate(
            json.loads((REPO_ROOT / "data" / "evidence_packs" / f"{t.symbol}.json").read_text(encoding="utf-8"))
        )
        for t in cohort.targets
    }
    audited_rows = []
    for ln in lines:
        obj = json.loads(ln)
        obj.pop("vendor_label", None)
        audited_rows.append(AuditedDossier.model_validate(obj))
    recomputed = summarize_audited_dossiers(cohort, packs, audited_rows)
    assert recomputed == bench

    # Verify macro averages match run values
    naked_runs = [r for r in bench["runs"] if r["arm"] == "naked_llm"]
    grounded_runs = [r for r in bench["runs"] if r["arm"] == "evidport_grounded"]
    assert len(naked_runs) == 3 and len(grounded_runs) == 3

    for g_run, n_run in zip(grounded_runs, naked_runs, strict=True):
        assert (
            g_run["metrics"]["citation_fabrication_or_unverified_rate"]["value"]
            <= n_run["metrics"]["citation_fabrication_or_unverified_rate"]["value"]
        )
        assert g_run["metrics"]["quantitative_metric_accuracy"]["value"] == 1.0

    # Verify README contains exact macro percentages from target_dossier_benchmark.json
    readme_text = readme_path.read_text(encoding="utf-8")
    macro_n = bench["macro_comparison"]["naked_3vendor_mean"]
    macro_g = bench["macro_comparison"]["grounded_3vendor_mean"]
    assert f"{macro_n['citation_fabrication_or_unverified_rate'] * 100:.1f}%" in readme_text
    assert f"{macro_g['citation_fabrication_or_unverified_rate'] * 100:.1f}%" in readme_text
    assert f"{macro_g['evidport_bev027_grounding_pass_rate'] * 100:.1f}%" in readme_text
    assert f"{macro_g['go_nogo_auroc']:.3f}" in readme_text

    # Verify docs/index.html embedded JSON integrity
    html_text = html_path.read_text(encoding="utf-8")
    match = re.search(
        r'<script id="explorer-data" type="application/json">(.*?)</script>',
        html_text,
        flags=re.DOTALL,
    )
    assert match is not None
    bundle = json.loads(match.group(1))
    assert len(bundle["targets"]) == 30
    assert len(bundle["vendors"]) == 3
    assert len(bundle["dossiers"]) == 180
    assert "PCSK9__openai_codex_gpt_6_2_sol__evidport_grounded" in bundle["dossiers"]
    assert "BACE1__anthropic_claude_sonnet_5_5__naked_llm" in bundle["dossiers"]

    # Verify SVGs conform to 960px width, >=13px font floor, zero foreignObject, zero dates
    for svg_name in ("hero-overview.svg", "benchmark-results.svg"):
        svg_path = REPO_ROOT / "docs" / "assets" / svg_name
        assert svg_path.is_file(), f"Missing {svg_path}"
        svg_raw = svg_path.read_text(encoding="utf-8")
        assert "foreignObject" not in svg_raw
        assert not re.search(r"\b202[4-9]-\d{2}-\d{2}\b", svg_raw)
        root_el = ET.fromstring(svg_raw)
        assert root_el.attrib.get("width") == "960"
        for elem in root_el.iter():
            fs = elem.attrib.get("font-size")
            if fs is not None:
                num = float(re.sub(r"px$", "", fs))
                assert num >= 13.0, f"Font size {fs} < 13px in {svg_name}"


def test_zero_host_paths_and_public_hygiene() -> None:
    hygiene = _load_hygiene_module()
    findings = hygiene.check_repository(REPO_ROOT, check_links=True)
    assert findings == [], f"Public hygiene findings: {findings}"
