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


def test_cli_works_without_optional_grounding_or_yaml_deps() -> None:
    import subprocess
    import sys

    code = (
        "import importlib.abc, sys\n"
        "class BlockOptional(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, fullname, path, target=None):\n"
        "        top = fullname.split('.')[0]\n"
        "        if top in {'bioevidence_validator', 'evidport', 'yaml'}:\n"
        "            raise ModuleNotFoundError(f'No module named {top!r}')\n"
        "        return None\n"
        "sys.meta_path.insert(0, BlockOptional())\n"
        "from target_dossier.cli import main\n"
        "try:\n"
        "    main(['--help'])\n"
        "except SystemExit as exc:\n"
        "    raise SystemExit(exc.code)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "run-benchmark" in proc.stdout


def test_quote_hazard_gates_empty_quote_and_percentage_word_boundaries() -> None:
    from target_dossier.grounding import DossierSemanticEvaluator

    hazard_abs = (
        "Clean opening sentence about the target pathway in human cells. "
        "In adultbrainsamples,which carried unmapped \ufffd glyphs, signaling changed markedly. "
        "Ongoing clinical trials and future real- world studies will clarify long-term durability."
    )
    sents = build_evidport_sentences(hazard_abs)
    art = LiteratureArticle(
        pmid="39999999",
        pmcid=None,
        doi=None,
        title="Target study in adultbrainsamples,which carried \ufffd unmapped glyphs",
        journal="Synthetic Journal",
        pub_year=2024,
        is_open_access=True,
        abstract_text=hazard_abs,
        abstract_sha256="b" * 64,
        sentences=sents,
    )

    # Empty or whitespace verbatim_quote must never be admitted via sentence_index
    admitted_empty, route_empty, _, _ = verify_evidport_quote(art, "", sentence_index=1)
    assert admitted_empty is False
    assert route_empty == "quote_too_short_or_missing"

    # Blocking text-layer hazards must block Route 1 (position), Route 2 (exact), Route 3a (subspan), and Route 3b (title)
    bad_sent = sents[1].text
    ok_r1, route_r1, _, _ = verify_evidport_quote(art, bad_sent, sentence_index=2)
    assert ok_r1 is False and route_r1 in {"missing_word_space", "unmapped_glyph"}

    ok_r2, route_r2, _, _ = verify_evidport_quote(art, bad_sent, sentence_index=None)
    assert ok_r2 is False and route_r2 in {"missing_word_space", "unmapped_glyph"}

    ok_r3a, route_r3a, _, _ = verify_evidport_quote(
        art, "adultbrainsamples,which carried unmapped \ufffd glyphs, signaling", sentence_index=None
    )
    assert ok_r3a is False and route_r3a in {"missing_word_space", "unmapped_glyph"}

    ok_r3b, route_r3b, _, _ = verify_evidport_quote(art, art.title, sentence_index=None)
    assert ok_r3b is False and route_r3b in {"missing_word_space", "unmapped_glyph"}

    # Isolated line-end hyphenation is admitted by explicit sentence position, held without position
    ok_pos, route_pos, _, _ = verify_evidport_quote(art, sents[2].text, sentence_index=3)
    assert ok_pos is True and route_pos == "sentence_position"
    ok_nopos, route_nopos, _, _ = verify_evidport_quote(art, sents[2].text, sentence_index=None)
    assert ok_nopos is False and route_nopos == "sentence_position_required"

    # Percentage word-boundary check: "20%" must NOT match "2024" or "20 mg"; "1%" must NOT match "Phase 1"
    ev = DossierSemanticEvaluator()
    j_year = ev.evaluate(
        "Treatment achieved a 20% objective response rate in clinical trial patients.",
        "In a 2024 randomized clinical trial of patients, treatment was evaluated for safety.",
        scope=("taxon:9606",),
    )
    assert j_year.label == "unsupported" and j_year.reason == "unverified_percentage"

    j_phase = ev.evaluate(
        "Treatment caused grade 3 toxicity in 1% of Phase 1 clinical trial patients.",
        "In Phase 1 clinical trial patients receiving 100 mg, grade 3 toxicity was monitored.",
        scope=("taxon:9606",),
    )
    assert j_phase.label == "unsupported" and j_phase.reason == "unverified_percentage"

    j_word = ev.evaluate(
        "Treatment achieved a 20% objective response rate in clinical trial patients.",
        "In clinical trial patients, treatment achieved a 20 percent objective response rate.",
        scope=("taxon:9606",),
    )
    assert j_word.label == "supported" and j_word.reason == "verified_entailment"


def test_p2_reconciled_none_drift_claude_model_svg_hook_safety_scorer_and_explorer(
    tmp_path: Path, monkeypatch
) -> None:
    import subprocess
    from unittest.mock import MagicMock

    from target_dossier import cli, llm_runner
    from target_dossier.scoring import compute_safety_red_flag_recall_item

    # 1. _invoke_claude passes configured model rather than hardcoded "sonnet"
    captured_cmd: list[str] = []

    def fake_run(cmd, **kwargs):
        captured_cmd.extend(cmd)
        res = MagicMock()
        res.returncode = 0
        res.stdout = json.dumps(
            {
                "is_error": False,
                "modelUsage": {"claude-sonnet-5-5": {}},
                "result": json.dumps(
                    {
                        "claims": [],
                        "decision": {"recommendation": "GO", "go_probability": 0.8},
                        "structured_metrics": {},
                    }
                ),
            }
        )
        res.stderr = ""
        return res

    monkeypatch.setattr(subprocess, "run", fake_run)
    _, resolved = llm_runner._invoke_claude("prompt", tmp_path, "claude-sonnet-5-5", 30)
    assert resolved == "claude-sonnet-5-5"
    assert captured_cmd[captured_cmd.index("--model") + 1] == "claude-sonnet-5-5"

    # 2. run-benchmark invokes write_benchmark_svgs alongside write_explorer_html
    svg_called: list[tuple[Path, Path]] = []
    monkeypatch.setattr(llm_runner, "generate_all_180_dossiers", lambda *a, **kw: [])
    monkeypatch.setattr(cli, "save_benchmark_outputs", lambda *a, **kw: None)
    monkeypatch.setattr(cli, "write_explorer_html", lambda *a, **kw: None)
    monkeypatch.setattr(cli, "write_benchmark_svgs", lambda b, a: svg_called.append((b, a)))
    import target_dossier.scoring as scoring_mod

    monkeypatch.setattr(scoring_mod, "score_all_dossiers", lambda *a, **kw: ({}, []))
    rc = cli.main(
        [
            "run-benchmark",
            "--results-dir",
            str(tmp_path / "res"),
            "--docs-html",
            str(tmp_path / "index.html"),
            "--assets-dir",
            str(tmp_path / "assets"),
            "--scratch-dir",
            str(tmp_path / "work"),
        ]
    )
    assert rc == 0
    assert svg_called == [(tmp_path / "res" / "target_dossier_benchmark.json", tmp_path / "assets")]

    # 3. None drift in pack.gnomad.loeuf / pli is recorded in reconciled_fields, and unmentioned pack flags get 0 recall
    cohort = load_cohort(REPO_ROOT / "data" / "targets_cohort.json")
    bace1_item = next(t for t in cohort.targets if t.symbol == "BACE1")
    pack = EvidencePack.model_validate(
        json.loads((REPO_ROOT / "data" / "evidence_packs" / "BACE1.json").read_text(encoding="utf-8"))
    )
    pack_none = pack.model_copy(
        update={"gnomad": pack.gnomad.model_copy(update={"loeuf": None, "pli": None})}
    )
    art = pack_none.literature[0]
    sent = art.sentences[0]
    dossier = TargetDossier(
        symbol="BACE1",
        vendor_id="openai_codex_gpt_6_2_sol",
        arm="evidport_grounded",
        resolved_model="gpt-6.2-sol",
        latency_seconds=1.0,
        genetics_summary="Genetics summary.",
        tractability_summary="Tractability summary.",
        safety_toxicity_summary="No adverse events mentioned here.",
        mechanism_pathways_summary="Mechanism summary.",
        clinical_landscape_summary="Clinical summary without specific halt terms.",
        structured_metrics=StructuredMetricsEstimate(
            max_clinical_phase=pack_none.opentargets.max_clinical_phase,
            genetic_association_score=pack_none.opentargets.genetic_association_score,
            gnomad_loeuf=0.42,
            gnomad_pli=0.88,
            tractability_sm=pack_none.opentargets.tractability.small_molecule,
            tractability_ab=pack_none.opentargets.tractability.antibody,
            tractability_protac=pack_none.opentargets.tractability.protac,
            has_safety_liability=True,
        ),
        safety_red_flags_reported=[],
        named_clinical_candidates=[],
        claims=[
            DossierClaim(
                claim_id="C1",
                section="genetics",
                statement="Unrelated neutral statement.",
                pmid=art.pmid,
                sentence_index=sent.index,
                verbatim_quote="nonexistent short",
                polarity="neutral",
            )
        ],
        decision=DossierDecision(
            recommendation="NO_GO",
            go_probability=0.1,
            executive_rationale="Program stopped.",
        ),
    )
    audited = audit_and_reconcile_dossier(dossier, pack_none, {a.pmid: a for a in pack_none.literature})
    assert "gnomad_loeuf" in audited.reconciled_fields
    assert "gnomad_pli" in audited.reconciled_fields
    assert audited.reconciled_metrics is not None
    assert audited.reconciled_metrics.gnomad_loeuf is None
    assert audited.reconciled_metrics.gnomad_pli is None
    assert compute_safety_red_flag_recall_item(audited, bace1_item, pack_none) == 0.0

    # 4. Bidirectional sentence-span highlight in explorer HTML
    html_text = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "aud.matched_stored_quote.includes(s.text)" in html_text


def test_committed_pack_grounded_claims_reaudit_with_zero_admission_flips() -> None:
    from target_dossier.models import AuditedDossier

    packs = {
        p.stem: EvidencePack.model_validate(json.loads(p.read_text(encoding="utf-8")))
        for p in (REPO_ROOT / "data" / "evidence_packs").glob("*.json")
        if p.name != "manifest.sha256.json"
    }
    article_lookup = {art.pmid: art for pack in packs.values() for art in pack.literature}

    dossiers_path = REPO_ROOT / "results" / "audited_dossiers.jsonl"
    lines = [ln for ln in dossiers_path.read_text(encoding="utf-8").splitlines() if ln.strip()]

    grounded_checked = 0
    legacy_tiebreaker_routes: list[tuple[str, str, str, bool, str]] = []
    for ln in lines:
        obj = json.loads(ln)
        obj.pop("vendor_label", None)
        aud = AuditedDossier.model_validate(obj)
        if aud.dossier.arm != "evidport_grounded":
            continue
        claims_by_id = {c.claim_id: c for c in aud.dossier.claims}
        for ca in aud.claim_audits:
            grounded_checked += 1
            claim = claims_by_id[ca.claim_id]
            assert ca.pmid is not None and ca.pmid in article_lookup
            admitted, route, matched, _ = verify_evidport_quote(
                article_lookup[ca.pmid],
                claim.verbatim_quote,
                claim.sentence_index,
            )
            assert admitted == ca.evidport_admitted, (
                f"Admission flip on {aud.dossier.symbol} {aud.dossier.vendor_id} {ca.claim_id}"
            )
            if ca.evidport_route == "ocr_tiebreaker":
                legacy_tiebreaker_routes.append(
                    (aud.dossier.symbol, aud.dossier.vendor_id, ca.claim_id, admitted, route)
                )
            if admitted:
                _, _, bev_hold = run_bev027_check(aud.dossier.symbol, claim, matched)
                expected_status = "quarantined" if bev_hold else "verified"
                assert expected_status == ca.status

    assert grounded_checked == 450
    assert len(legacy_tiebreaker_routes) == 2
    assert all(admitted and route == "sentence_position" for *_, admitted, route in legacy_tiebreaker_routes)

    # Multi-space / newline-heavy raw abstract uses consistent collapsed sentence coordinates across Route 1 & Route 2
    messy_raw = "  First   clean   sentence  in   patients.\n\n   Second   clean   sentence  with   durable   response.  "
    messy_sents = build_evidport_sentences(messy_raw)
    messy_art = LiteratureArticle(
        pmid="38888888",
        pmcid=None,
        doi=None,
        title="Consistent   whitespace   handling",
        journal="Synthetic",
        pub_year=2024,
        is_open_access=True,
        abstract_text=messy_raw,
        abstract_sha256="c" * 64,
        sentences=messy_sents,
    )
    ok1, rt1, m1, _ = verify_evidport_quote(
        messy_art,
        "Second clean sentence with durable response.",
        sentence_index=2,
    )
    assert ok1 is True and rt1 == "clean_text_layer"
    assert m1 == "Second clean sentence with durable response."

    ok2, rt2, m2, _ = verify_evidport_quote(
        messy_art,
        "Second clean sentence with durable response.",
        sentence_index=None,
    )
    assert ok2 is True and rt2 == "clean_text_layer"
    assert m2 == "Second clean sentence with durable response."
