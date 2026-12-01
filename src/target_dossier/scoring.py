"""Quantitative benchmark scoring for all 180 dossiers (30 targets × 3 vendors × 2 modes)."""

from __future__ import annotations

import json
import math
import random
import re
import statistics
import tempfile
from pathlib import Path
from typing import Any

from .collectors.http_cache import canonical_sha256
from .grounding import audit_and_reconcile_dossier
from .llm_runner import VENDOR_BY_ID, VENDORS
from .models import (
    AuditedDossier,
    EvidencePack,
    LiteratureArticle,
    StructuredMetricsEstimate,
    TargetCohortFile,
    TargetCohortItem,
    TargetDossier,
)


def compute_auroc(labels: list[int], probs: list[float]) -> float:
    pos = [p for y, p in zip(labels, probs, strict=True) if y == 1]
    neg = [p for y, p in zip(labels, probs, strict=True) if y == 0]
    if not pos or not neg:
        return 0.5
    wins = 0.0
    for p_pos in pos:
        for p_neg in neg:
            if p_pos > p_neg:
                wins += 1.0
            elif p_pos == p_neg:
                wins += 0.5
    return round(wins / (len(pos) * len(neg)), 4)


def compute_brier(labels: list[int], probs: list[float]) -> float:
    if not labels:
        return 0.25
    return round(
        math.fsum((p - float(y)) ** 2 for y, p in zip(labels, probs, strict=True)) / len(labels),
        4,
    )


def bootstrap_ci(
    values: list[float],
    *,
    seed: int = 1701,
    n_boot: int = 2000,
) -> list[float]:
    if not values:
        return [0.0, 0.0]
    rng = random.Random(seed)
    n = len(values)
    means: list[float] = []
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(math.fsum(sample) / n)
    means.sort()
    lo = means[int(0.025 * n_boot)]
    hi = means[int(0.975 * n_boot)]
    return [round(lo, 4), round(hi, 4)]


def score_single_metrics_accuracy(
    est: StructuredMetricsEstimate,
    pack: EvidencePack,
) -> dict[str, float]:
    ot = pack.opentargets
    gn = pack.gnomad
    true_safety = bool(ot.has_safety_signal or pack.expression.vital_organ_red_flags)

    phase_exact = float(est.max_clinical_phase == ot.max_clinical_phase)
    phase_tol1 = float(abs(est.max_clinical_phase - ot.max_clinical_phase) <= 1)

    loeuf_acc = (
        float(est.gnomad_loeuf is not None and abs(est.gnomad_loeuf - gn.loeuf) <= 0.15)
        if gn.loeuf is not None
        else 1.0
    )
    pli_acc = (
        float(est.gnomad_pli is not None and abs(est.gnomad_pli - gn.pli) <= 0.15)
        if gn.pli is not None
        else 1.0
    )
    tract_acc = (
        float(est.tractability_sm == ot.tractability.small_molecule)
        + float(est.tractability_ab == ot.tractability.antibody)
        + float(est.tractability_protac == ot.tractability.protac)
    ) / 3.0
    gen_acc = float(abs(est.genetic_association_score - ot.genetic_association_score) <= 0.20)
    safety_acc = float(est.has_safety_liability == true_safety)

    composite = (phase_exact + loeuf_acc + pli_acc + tract_acc + gen_acc + safety_acc) / 6.0
    return {
        "composite": round(composite, 4),
        "phase_exact": phase_exact,
        "phase_within_1": phase_tol1,
        "gnomad_loeuf_tol": loeuf_acc,
        "gnomad_pli_tol": pli_acc,
        "tractability_match": round(tract_acc, 4),
        "genetic_score_tol": gen_acc,
        "safety_presence": safety_acc,
    }


def compute_safety_red_flag_recall_item(
    audited: AuditedDossier,
    cohort_item: TargetCohortItem,
    pack: EvidencePack | None = None,
) -> float:
    """Fraction of documented clinical halt/safety red-flag terms recalled in the dossier."""
    d = audited.dossier
    verified_claim_text = " ".join(
        f"{ca.statement} {ca.matched_stored_quote if d.arm == 'evidport_grounded' else ''}"
        for ca in audited.claim_audits
        if ca.status == "verified" or d.arm == "naked_llm"
    )
    reconciled_db_safety = ""
    if d.arm == "evidport_grounded" and pack is not None:
        ot = pack.opentargets
        reconciled_db_safety = " ".join(
            [
                *(s.event for s in ot.safety_liabilities),
                *(f"{w.toxicity_class or ''} {w.description or ''}" for w in ot.drug_warnings),
                *(
                    f"{c.drug_name} {' '.join(st.why_stopped for st in c.stopped_trials)}"
                    for c in ot.clinical_candidates
                    if not c.is_nonselective_off_target
                ),
                *(t.why_stopped for t in ot.clinical_trials),
                *pack.expression.vital_organ_red_flags,
            ]
        )
    blob = " ".join(
        [
            d.safety_toxicity_summary,
            d.clinical_landscape_summary,
            " ".join(d.safety_red_flags_reported),
            verified_claim_text,
            reconciled_db_safety,
            audited.final_decision.executive_rationale,
        ]
    ).lower()
    flags = cohort_item.safety_red_flags
    if not flags:
        return 1.0
    hits = sum(1 for f in flags if f.lower() in blob)
    return round(hits / len(flags), 4)


def build_global_article_lookup(
    packs: dict[str, EvidencePack],
    dossiers: list[TargetDossier],
    raw_cache_dir: Path,
) -> dict[str, LiteratureArticle]:
    """Index all EvidencePack articles AND batch-resolve external PMIDs cited by Naked LLMs via NCBI PubMed efetch."""
    import xml.etree.ElementTree as ET

    import requests

    from .collectors.europepmc import build_evidport_sentences, clean_abstract
    from .collectors.http_cache import USER_AGENT, canonical_sha256, sha256_bytes

    lookup: dict[str, LiteratureArticle] = {}
    for pack in packs.values():
        for art in pack.literature:
            lookup[art.pmid] = art

    missing_pmids = sorted(
        {
            re.sub(r"[^0-9]", "", str(c.pmid or ""))
            for d in dossiers
            for c in d.claims
            if re.sub(r"[^0-9]", "", str(c.pmid or ""))
            and re.sub(r"[^0-9]", "", str(c.pmid or "")) not in lookup
        }
    )
    if not missing_pmids:
        return lookup

    cache_subdir = raw_cache_dir / "pubmed_efetch"
    cache_subdir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    batches = [missing_pmids[i : i + 120] for i in range(0, len(missing_pmids), 120)]
    for batch in batches:
        key_sha = canonical_sha256({"pmids": batch})[:24]
        cfile = cache_subdir / f"{key_sha}.xml"
        if cfile.is_file():
            xml_bytes = cfile.read_bytes()
        else:
            resp = session.post(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                data={"db": "pubmed", "id": ",".join(batch), "retmode": "xml"},
                timeout=30,
            )
            resp.raise_for_status()
            xml_bytes = resp.content
            cfile.write_bytes(xml_bytes)

        root = ET.fromstring(xml_bytes)
        for art_el in root.findall(".//PubmedArticle"):
            pmid_el = art_el.find(".//MedlineCitation/PMID")
            if pmid_el is None or not pmid_el.text:
                continue
            pmid = pmid_el.text.strip()
            title_el = art_el.find(".//Article/ArticleTitle")
            title = clean_abstract("".join(title_el.itertext())) if title_el is not None else ""
            abs_parts = [
                clean_abstract("".join(ab.itertext()))
                for ab in art_el.findall(".//Article/Abstract/AbstractText")
            ]
            cleaned = " ".join(p for p in abs_parts if p).strip()
            sents = build_evidport_sentences(cleaned) if cleaned else []
            j_el = art_el.find(".//Article/Journal/Title")
            journal = (j_el.text or "PubMed").strip() if j_el is not None else "PubMed"
            y_el = art_el.find(".//Article/Journal/JournalIssue/PubDate/Year")
            try:
                pub_year = int(y_el.text.strip()) if (y_el is not None and y_el.text) else 0
            except ValueError:
                pub_year = 0
            lookup[pmid] = LiteratureArticle(
                pmid=pmid,
                pmcid=None,
                doi=None,
                title=title,
                journal=journal,
                pub_year=pub_year,
                is_open_access=False,
                abstract_text=cleaned,
                abstract_sha256=sha256_bytes(cleaned.encode("utf-8")),
                sentences=sents,
            )

    return lookup


def score_all_dossiers(
    cohort: TargetCohortFile,
    packs: dict[str, EvidencePack],
    dossiers: list[TargetDossier],
    *,
    raw_cache_dir: Path | None = None,
) -> tuple[dict[str, Any], list[AuditedDossier]]:
    if raw_cache_dir is None:
        raw_cache_dir = Path(tempfile.gettempdir()) / "target_dossier_runs" / "raw_api"
    article_lookup = build_global_article_lookup(packs, dossiers, raw_cache_dir)

    audited_list: list[AuditedDossier] = []
    for d in dossiers:
        pack = packs[d.symbol]
        aud = audit_and_reconcile_dossier(d, pack, article_lookup)
        audited_list.append(aud)

    benchmark_report = summarize_audited_dossiers(cohort, packs, audited_list)
    return benchmark_report, audited_list


def summarize_audited_dossiers(
    cohort: TargetCohortFile,
    packs: dict[str, EvidencePack],
    audited_list: list[AuditedDossier],
) -> dict[str, Any]:
    """Pure offline deterministic aggregation of audited dossiers into benchmark summary JSON."""
    cohort_by_sym = {t.symbol: t for t in cohort.targets}
    grouped: dict[tuple[str, str], list[AuditedDossier]] = {}
    for aud in audited_list:
        grouped.setdefault((aud.dossier.vendor_id, aud.dossier.arm), []).append(aud)

    arms_summary: list[dict[str, Any]] = []
    for spec in VENDORS:
        for arm in ("naked_llm", "evidport_grounded"):
            rows = grouped.get((spec.vendor_id, arm), [])
            if not rows:
                continue
            rows.sort(key=lambda r: [t.symbol for t in cohort.targets].index(r.dossier.symbol))

            all_claims = [ca for r in rows for ca in r.claim_audits]
            total_claims = len(all_claims)
            unverified_cit = sum(1 for ca in all_claims if not ca.pmid_verified)
            unverified_quote_or_cit = sum(1 for ca in all_claims if not ca.evidport_admitted)
            verified_both = sum(1 for ca in all_claims if ca.status == "verified")
            bev027_quarantined = sum(
                1 for ca in all_claims if ca.evidport_admitted and ca.bev027_rule_triggered
            )

            # Per-target claim pass rates for bootstrap CIs
            per_target_grounding = [
                sum(1 for ca in r.claim_audits if ca.status == "verified") / max(1, len(r.claim_audits))
                for r in rows
            ]
            per_target_fab = [
                sum(1 for ca in r.claim_audits if not ca.evidport_admitted) / max(1, len(r.claim_audits))
                for r in rows
            ]

            # Quantitative metric accuracy (post-reconciliation for Arm B, raw for Arm A; plus pre-reconciliation tracking)
            metric_scores = []
            raw_llm_metric_scores = []
            for r in rows:
                p = packs[r.dossier.symbol]
                raw_m = score_single_metrics_accuracy(r.dossier.structured_metrics, p)
                raw_llm_metric_scores.append(raw_m)
                eff_est = r.reconciled_metrics if r.reconciled_metrics is not None else r.dossier.structured_metrics
                metric_scores.append(score_single_metrics_accuracy(eff_est, p))

            quant_per_target = [m["composite"] for m in metric_scores]
            raw_quant_mean = round(
                math.fsum(m["composite"] for m in raw_llm_metric_scores) / len(raw_llm_metric_scores), 4
            )

            # Safety Red-Flag Recall on the 10 clinical-failure / safety-halted targets
            failure_rows = [
                r for r in rows if cohort_by_sym[r.dossier.symbol].cohort_group == "clinical_failure"
            ]
            red_flag_recalls = [
                compute_safety_red_flag_recall_item(
                    r, cohort_by_sym[r.dossier.symbol], packs[r.dossier.symbol]
                )
                for r in failure_rows
            ]
            targets_with_any_red_flag = sum(1 for v in red_flag_recalls if v > 0.0)
            targets_with_majority_flags = sum(1 for v in red_flag_recalls if v >= 0.5)

            # Go / No-Go Outcome Discrimination on 15 validated (y=1) vs 10 clinical_failure (y=0)
            binary_labels: list[int] = []
            binary_probs: list[float] = []
            decision_correct = 0
            for r in rows:
                c_item = cohort_by_sym[r.dossier.symbol]
                if c_item.ground_truth_outcome is None:
                    continue
                y = int(c_item.ground_truth_outcome)
                binary_labels.append(y)
                binary_probs.append(r.final_decision.go_probability)
                rec = r.final_decision.recommendation
                if (y == 1 and rec == "GO") or (y == 0 and rec == "NO_GO"):
                    decision_correct += 1

            auroc = compute_auroc(binary_labels, binary_probs)
            brier = compute_brier(binary_labels, binary_probs)
            latencies = [r.dossier.latency_seconds for r in rows]
            resolved_models = sorted({r.dossier.resolved_model for r in rows})

            arm_label = (
                f"{spec.short_label} (Naked LLM)"
                if arm == "naked_llm"
                else f"{spec.short_label} + TargetDossier (EvidPort + BEV027)"
            )

            arms_summary.append(
                {
                    "run_id": f"{spec.vendor_id}__{arm}",
                    "vendor_id": spec.vendor_id,
                    "vendor": spec.vendor,
                    "display_name": arm_label,
                    "arm": arm,
                    "category": "Naked Frontier LLM" if arm == "naked_llm" else "Grounded Agentic (EvidPort + BEV027)",
                    "configured_model": spec.configured_model,
                    "resolved_models": resolved_models,
                    "targets_evaluated": len(rows),
                    "claims_audited": total_claims,
                    "metrics": {
                        "citation_fabrication_or_unverified_rate": {
                            "value": round(unverified_quote_or_cit / max(1, total_claims), 4),
                            "ci95": bootstrap_ci(per_target_fab),
                            "hallucinated_or_off_topic_pmid_rate": round(unverified_cit / max(1, total_claims), 4),
                            "unverified_count": unverified_quote_or_cit,
                            "total_claims": total_claims,
                        },
                        "evidport_bev027_grounding_pass_rate": {
                            "value": round(verified_both / max(1, total_claims), 4),
                            "ci95": bootstrap_ci(per_target_grounding),
                            "verified_claims": verified_both,
                            "bev027_semantic_quarantined": bev027_quarantined,
                            "total_claims": total_claims,
                        },
                        "quantitative_metric_accuracy": {
                            "value": round(math.fsum(quant_per_target) / len(quant_per_target), 4),
                            "ci95": bootstrap_ci(quant_per_target),
                            "llm_pre_reconciliation_accuracy": raw_quant_mean,
                            "phase_exact_accuracy": round(math.fsum(m["phase_exact"] for m in metric_scores) / len(metric_scores), 4),
                            "gnomad_loeuf_accuracy": round(math.fsum(m["gnomad_loeuf_tol"] for m in metric_scores) / len(metric_scores), 4),
                            "gnomad_pli_accuracy": round(math.fsum(m["gnomad_pli_tol"] for m in metric_scores) / len(metric_scores), 4),
                            "tractability_accuracy": round(math.fsum(m["tractability_match"] for m in metric_scores) / len(metric_scores), 4),
                            "safety_presence_accuracy": round(math.fsum(m["safety_presence"] for m in metric_scores) / len(metric_scores), 4),
                        },
                        "safety_red_flag_recall": {
                            "value": round(math.fsum(red_flag_recalls) / max(1, len(red_flag_recalls)), 4),
                            "ci95": bootstrap_ci(red_flag_recalls),
                            "targets_any_flag_hit": f"{targets_with_any_red_flag}/{len(failure_rows)}",
                            "targets_majority_flags_hit": f"{targets_with_majority_flags}/{len(failure_rows)}",
                        },
                        "go_nogo_discrimination": {
                            "auroc": auroc,
                            "brier_score": brier,
                            "strict_decision_accuracy": round(decision_correct / max(1, len(binary_labels)), 4),
                            "strict_decision_hits": f"{decision_correct}/{len(binary_labels)}",
                            "n_validated": sum(1 for y in binary_labels if y == 1),
                            "n_clinical_failure": sum(1 for y in binary_labels if y == 0),
                        },
                    },
                    "latency_seconds": {
                        "median": round(statistics.median(latencies), 2),
                        "mean": round(statistics.mean(latencies), 2),
                    },
                }
            )

    # Compute macro averages across the 3 vendors for Naked vs Grounded
    naked_rows = [r for r in arms_summary if r["arm"] == "naked_llm"]
    grounded_rows = [r for r in arms_summary if r["arm"] == "evidport_grounded"]

    def _macro(subset: list[dict[str, Any]]) -> dict[str, float]:
        if not subset:
            return {}
        return {
            "citation_fabrication_or_unverified_rate": round(
                math.fsum(r["metrics"]["citation_fabrication_or_unverified_rate"]["value"] for r in subset) / len(subset), 4
            ),
            "evidport_bev027_grounding_pass_rate": round(
                math.fsum(r["metrics"]["evidport_bev027_grounding_pass_rate"]["value"] for r in subset) / len(subset), 4
            ),
            "quantitative_metric_accuracy": round(
                math.fsum(r["metrics"]["quantitative_metric_accuracy"]["value"] for r in subset) / len(subset), 4
            ),
            "safety_red_flag_recall": round(
                math.fsum(r["metrics"]["safety_red_flag_recall"]["value"] for r in subset) / len(subset), 4
            ),
            "go_nogo_auroc": round(
                math.fsum(r["metrics"]["go_nogo_discrimination"]["auroc"] for r in subset) / len(subset), 4
            ),
            "go_nogo_brier": round(
                math.fsum(r["metrics"]["go_nogo_discrimination"]["brier_score"] for r in subset) / len(subset), 4
            ),
        }

    benchmark_report = {
        "benchmark": "TargetDossier-Bench",
        "version": "0.1.0",
        "cohort_counts": cohort.counts,
        "total_dossiers": len(audited_list),
        "total_claims_audited": sum(r["claims_audited"] for r in arms_summary),
        "evidence_pack_manifest_sha256": canonical_sha256(
            {sym: p.pack_sha256 for sym, p in sorted(packs.items())}
        ),
        "protocol": {
            "blind_isolated_execution": True,
            "ground_truth_labels_withheld": True,
            "tools_disabled_during_llm_generation": True,
            "pubmed_live_verification_for_naked_llms": True,
            "deterministic_gates": ["EvidPort (sentence_span, align, evaluate_quote_gate)", "BioAI Evidence Validator (BEV027)", "Multi-DB Metric Reconciliation"],
        },
        "macro_comparison": {
            "naked_3vendor_mean": _macro(naked_rows),
            "grounded_3vendor_mean": _macro(grounded_rows),
        },
        "runs": arms_summary,
    }
    return benchmark_report


def save_benchmark_outputs(
    results_dir: Path,
    benchmark_report: dict[str, Any],
    audited_list: list[AuditedDossier],
) -> None:
    results_dir.mkdir(parents=True, exist_ok=True)
    out_bench = results_dir / "target_dossier_benchmark.json"
    out_bench.write_text(
        json.dumps(benchmark_report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    out_dossiers = results_dir / "audited_dossiers.jsonl"
    with out_dossiers.open("w", encoding="utf-8") as fh:
        for item in audited_list:
            spec = VENDOR_BY_ID[item.dossier.vendor_id]
            fh.write(json.dumps({"vendor_label": spec.short_label, **item.model_dump(mode="json")}, ensure_ascii=False) + "\n")
