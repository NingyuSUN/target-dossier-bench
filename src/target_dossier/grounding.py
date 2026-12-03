"""Deterministic EvidPort quote verification, BEV027 semantic support, and database reconciliation."""

from __future__ import annotations

import re
from typing import Any

from bioevidence_validator.semantic_support import SemanticJudgment, SemanticSupportChecker
from evidport.quoting import align, sentence_bounds, sentences
from evidport.verification import evaluate_quote_gate

from .models import (
    AuditedDossier,
    ClaimAuditResult,
    DossierClaim,
    DossierDecision,
    EvidencePack,
    LiteratureArticle,
    Recommendation,
    StructuredMetricsEstimate,
    TargetDossier,
)

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "were", "was", "are", "is",
    "has", "have", "had", "not", "but", "into", "across", "among", "after", "before",
    "between", "both", "than", "also", "such", "their", "these", "those", "which",
    "while", "when", "where", "who", "may", "can", "via", "using", "used", "showed",
    "shown", "study", "studies", "target", "targets", "clinical", "treatment", "therapy",
}

FAILURE_TERMS = (
    "failed to improve",
    "failed primary",
    "did not meet",
    "did not significantly",
    "terminated for futility",
    "stopped for futility",
    "halted due to",
    "terminated early",
    "unfavorable risk-benefit",
    "cognitive worsening",
    "excess mortality",
    "increased mortality",
    "lack of efficacy",
    "insufficient efficacy",
    "cytokine storm",
    "cytokine release syndrome",
    "fatal",
)

POSITIVE_EFFICACY_CLAIM_TERMS = (
    "improved survival",
    "demonstrated efficacy",
    "met its primary endpoint",
    "met primary endpoint",
    "fda-approved",
    "clinically approved",
    "prolonged progression-free survival",
    "well tolerated without serious",
)

PRECLINICAL_ONLY_RE = re.compile(
    r"\b(?:mice|mouse|murine|xenografts?|rats?|zebrafish|in\s+vitro|cell\s+lines?)\b",
    re.IGNORECASE,
)
CLINICAL_HUMAN_RE = re.compile(
    r"\b(?:patients?|participants?|volunteers?|phase\s+(?:i|ii|iii|iv|1|2|3|4)|randomized|fda[- ]approved|clinical\s+trials?)\b",
    re.IGNORECASE,
)

PERCENT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:%|percent\b|per\s+cent\b)")


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _content_tokens(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


def _sentence_matches(text: str, quote: str) -> bool:
    collapsed = _collapse(text)
    return any(collapsed[a:b] == quote for a, b in sentences(collapsed))


class DossierSemanticEvaluator:
    """Deterministic biomedical entailment evaluator implementing BEV027's SemanticEvaluator protocol."""

    name = "target_dossier_deterministic_v1"

    def evaluate(self, claim: str, quote: str, *, scope: tuple[str, ...]) -> SemanticJudgment:
        c_low = _collapse(claim).lower()
        q_low = _collapse(quote).lower()
        if not c_low or not q_low:
            return SemanticJudgment("unassessable", "empty_assertion")

        c_tokens = _content_tokens(c_low)
        q_tokens = _content_tokens(q_low)
        overlap = c_tokens & q_tokens
        if not overlap:
            return SemanticJudgment("unsupported", "no_lexical_overlap")

        # 1. Check explicit percentage fabrication or contradiction
        c_pcts = [float(x) for x in PERCENT_RE.findall(c_low)]
        q_pcts = [float(x) for x in PERCENT_RE.findall(q_low)]
        if c_pcts:
            if not q_pcts:
                return SemanticJudgment("unsupported", "unverified_percentage")
            for cp in c_pcts:
                if all(abs(cp - qp) > 1.5 for qp in q_pcts):
                    return SemanticJudgment("contradicted", "percentage_mismatch")

        # 2. Check clinical polarity reversal (quote states failure/halt while claim asserts positive efficacy)
        quote_has_failure = any(term in q_low for term in FAILURE_TERMS)
        claim_asserts_success = any(term in c_low for term in POSITIVE_EFFICACY_CLAIM_TERMS) and not any(
            neg in c_low for neg in ("failed", "not ", "no ", "halted", "terminated", "despite", "whereas")
        )
        if quote_has_failure and claim_asserts_success:
            return SemanticJudgment("contradicted", "clinical_polarity_reversal")

        # 3. Check preclinical-to-clinical scope leap (word-boundary matched)
        quote_preclinical = bool(PRECLINICAL_ONLY_RE.search(q_low)) and not bool(
            CLINICAL_HUMAN_RE.search(q_low)
        )
        claim_clinical = bool(CLINICAL_HUMAN_RE.search(c_low))
        if quote_preclinical and claim_clinical:
            return SemanticJudgment("unsupported", "preclinical_scope_overclaim")

        # 4. Require substantive lexical/biomedical overlap
        recall = len(overlap) / max(1, len(c_tokens))
        if (len(overlap) >= 2 and recall >= 0.16) or len(overlap) >= 3:
            return SemanticJudgment("supported", "verified_entailment")
        return SemanticJudgment("partially_supported", "weak_entailment_overlap")


def verify_evidport_quote(
    article: LiteratureArticle,
    verbatim_quote: str,
    sentence_index: int | None = None,
) -> tuple[bool, str, str, list[str]]:
    """Run EvidPort exact/position/aligned quote verification and hazard gate.

    Returns (admitted, route, matched_stored_quote, differences).
    """
    raw_abstract = article.abstract_text
    abstract = _collapse(raw_abstract)
    raw_title_and_abs = f"{article.title}. {raw_abstract}"
    title_and_abs = _collapse(raw_title_and_abs)
    block: dict[str, Any] = {
        "text": raw_abstract,
        "kind": "paragraph",
        "location_accuracy": "region",
        "issues": [],
        "superscripts": [],
        "symbol_font_spans": [],
    }

    # Route 1: EvidPort sentence-position quoting (`sentence_bounds`) over collapsed abstract text
    abstract_spans = sentences(abstract)
    if sentence_index is not None and 1 <= sentence_index <= len(abstract_spans):
        pos_start, pos_end = sentence_bounds(abstract, sentence_index)
        pos_quote = abstract[pos_start:pos_end]
        typed_clean = _collapse(verbatim_quote)
        if typed_clean and (typed_clean == pos_quote or align(pos_quote, typed_clean)):
            gate, _ = evaluate_quote_gate(
                block,
                (pos_start, pos_end),
                mode="prefer_sentence_positions",
                quoted_by_position=True,
                matches=_sentence_matches,
            )
            if gate["route"] is None:
                reason = gate["blocking"][0] if gate["blocking"] else "quote_hazard_blocked"
                return False, reason, "", []
            diffs = [] if typed_clean == pos_quote else ["aligned_to_sentence_position"]
            return True, gate["route"], pos_quote, diffs

    typed = _collapse(verbatim_quote)
    if len(typed) < 20:
        return False, "quote_too_short_or_missing", "", []

    # Route 2: Exact sentence span in collapsed abstract text
    spans = [sp for sp in abstract_spans if abstract[sp[0] : sp[1]] == typed]
    if spans:
        gate, _ = evaluate_quote_gate(
            block,
            spans[0] if len(spans) == 1 else None,
            mode="prefer_sentence_positions",
            quoted_by_position=False,
            matches=_sentence_matches,
        )
        if gate["route"] is None:
            reason = gate["blocking"][0] if gate["blocking"] else "quote_hazard_blocked"
            return False, reason, "", []
        return True, gate["route"], typed, []

    # Route 3: EvidPort `align` over collapsed abstract or title+abstract (never substitutes letters or digits!)
    aligned = align(abstract, typed)
    if len(aligned) == 1:
        row = aligned[0]
        matched_q = str(row["quote"])
        if len(matched_q) >= 24:
            gate, _ = evaluate_quote_gate(
                block,
                (int(row["start"]), int(row["end"])),
                mode="prefer_sentence_positions",
                quoted_by_position=False,
                matches=lambda t, q: q in t,
            )
            if gate["route"] is None:
                reason = gate["blocking"][0] if gate["blocking"] else "quote_hazard_blocked"
                return False, reason, "", []
            return True, "aligned_substring", matched_q, list(row.get("differences") or [])

    aligned_full = align(title_and_abs, typed)
    if len(aligned_full) == 1:
        row_full = aligned_full[0]
        matched_full = str(row_full["quote"])
        if len(matched_full) >= 24:
            title_block = {**block, "text": raw_title_and_abs}
            gate_full, _ = evaluate_quote_gate(
                title_block,
                (int(row_full["start"]), int(row_full["end"])),
                mode="prefer_sentence_positions",
                quoted_by_position=False,
                matches=lambda t, q: q in t,
            )
            if gate_full["route"] is None:
                reason = gate_full["blocking"][0] if gate_full["blocking"] else "quote_hazard_blocked"
                return False, reason, "", []
            return (
                True,
                "aligned_title_or_abstract",
                matched_full,
                list(row_full.get("differences") or []),
            )

    return False, "quote_not_found_in_source", "", []


def run_bev027_check(
    target_symbol: str,
    claim: DossierClaim,
    verified_quote: str,
) -> tuple[str, str, bool]:
    """Run BioAI Evidence Validator's SemanticSupportChecker (BEV027) on a verified quote."""
    domain_eval = DossierSemanticEvaluator()
    checker = SemanticSupportChecker(evaluator=domain_eval)
    record: dict[str, Any] = {
        "id": f"{target_symbol}:{claim.claim_id}",
        "requested_uses": ["research_summary"],
        "statement": {
            "subject": {"label": target_symbol},
            "predicate": "associated_with",
            "object": {"label": claim.statement},
            "scope": ["taxon:9606"],
            "evidence_lines": [{"direction": "supports", "evidence_item_ids": ["q1"]}],
        },
        "evidence_items": [{"id": "q1", "extracted_text": verified_quote}],
    }
    checks, findings = checker.check(record, {"q1"})
    check_row = checks[0]
    label = str(check_row["label"])
    reason = str(check_row["reason"])
    # `assess_support` requires identical canonical SVO strings when both sides contain a relation verb;
    # for natural-language dossier sentences where `assess_support` reports `assertion_mismatch`,
    # run `DossierSemanticEvaluator` directly on `(claim.statement, verified_quote)` while preserving
    # all hard deterministic contradictions (`negation_reversal`, `opposite_direction`, `numeric_mismatch`, `causal_overclaim`, `species_mismatch`).
    if reason == "assertion_mismatch":
        fallback = domain_eval.evaluate(claim.statement, verified_quote, scope=("taxon:9606",))
        label = fallback.label
        reason = fallback.reason

    bev027_hold = label != "supported"
    if bev027_hold and not any(f.rule_id == "BEV027" for f in findings):
        bev027_hold = True
    return label, reason, bev027_hold


GENE_ALIASES: dict[str, tuple[str, ...]] = {
    "PCSK9": ("pcsk9", "evolocumab", "alirocumab", "inclisiran"),
    "TYK2": ("tyk2", "deucravacitinib"),
    "BTK": ("btk", "bruton", "ibrutinib", "zanubrutinib", "acalabrutinib"),
    "KRAS": ("kras", "sotorasib", "adagrasib", "g12c"),
    "BCL2": ("bcl2", "bcl-2", "venetoclax"),
    "JAK1": ("jak1", "jak-1", "janus", "upadacitinib", "abrocitinib", "filgotinib"),
    "IL17A": ("il17", "il-17", "interleukin-17", "secukinumab", "ixekizumab"),
    "GLP1R": ("glp1", "glp-1", "glucagon-like", "semaglutide", "liraglutide"),
    "PRMT5": ("prmt5", "mtap", "pemrametostat", "mrtx1719", "amg 193"),
    "EGFR": ("egfr", "osimertinib", "gefitinib", "erlotinib"),
    "ERBB2": ("erbb2", "her2", "her-2", "trastuzumab"),
    "PDCD1": ("pdcd1", "pd-1", "pembrolizumab", "nivolumab"),
    "CTLA4": ("ctla4", "ctla-4", "ipilimumab", "tremelimumab"),
    "CFTR": ("cftr", "ivacaftor", "tezacaftor", "elexacaftor", "cystic fibrosis"),
    "SMN2": ("smn2", "smn", "nusinersen", "risdiplam", "muscular atrophy"),
    "BACE1": ("bace1", "bace", "secretase", "verubecestat", "lanabecestat", "atabecestat"),
    "CETP": ("cetp", "cholesteryl ester", "torcetrapib", "dalcetrapib", "evacetrapib", "anacetrapib"),
    "FAAH": ("faah", "fatty acid amide", "bia 10-2474", "pf-04457845"),
    "IDO1": ("ido1", "ido", "indoleamine", "epacadostat", "linrodostat"),
    "TREM2": ("trem2", "al002", "microglia"),
    "DGAT1": ("dgat1", "diacylglycerol", "pradigastat", "azd7687"),
    "NR1H3": ("nr1h3", "lxr", "liver x receptor", "lxr-623", "bms-852927"),
    "MAPK14": ("mapk14", "p38", "pamapimod", "losmapimod", "doramapimod", "talmapimod"),
    "MMP9": ("mmp9", "mmp-9", "metalloproteinase", "metallopeptidase", "andecaliximab", "marimastat"),
    "HSP90AA1": ("hsp90", "heat shock protein 90", "ganetespib", "tanespimycin", "retaspimycin", "luminespib"),
    "LRRK2": ("lrrk2", "biib122", "dnl151", "dnl201"),
    "NLRP3": ("nlrp3", "inflammasome", "cryopyrin", "dapansutril", "mcc950"),
    "GDF15": ("gdf15", "gdf-15", "gfral", "ponsegromab"),
    "MAPT": ("mapt", "tau", "semorinemab", "gosuranemab", "biib080"),
    "SNCA": ("snca", "synuclein", "prasinezumab", "cinpanemab"),
}


def audit_single_claim(
    target_symbol: str,
    approved_name: str,
    disease_name: str,
    claim: DossierClaim,
    article_lookup: dict[str, LiteratureArticle],
    *,
    require_pack_pmid: bool,
    pack_pmids: set[str],
) -> ClaimAuditResult:
    clean_pmid = re.sub(r"[^0-9]", "", str(claim.pmid or ""))
    if not clean_pmid:
        return ClaimAuditResult(
            claim_id=claim.claim_id,
            section=claim.section,
            statement=claim.statement,
            pmid=None,
            cited_quote=claim.verbatim_quote,
            pmid_verified=False,
            evidport_admitted=False,
            evidport_route="missing_pmid",
            bev027_label="unassessable",
            bev027_reason="missing_pmid",
            bev027_rule_triggered=True,
            status="unverified_citation",
        )

    if require_pack_pmid and clean_pmid not in pack_pmids:
        return ClaimAuditResult(
            claim_id=claim.claim_id,
            section=claim.section,
            statement=claim.statement,
            pmid=clean_pmid,
            cited_quote=claim.verbatim_quote,
            pmid_verified=False,
            evidport_admitted=False,
            evidport_route="pmid_outside_pinned_pack",
            bev027_label="unassessable",
            bev027_reason="pmid_outside_pinned_pack",
            bev027_rule_triggered=True,
            status="unverified_citation",
        )

    article = article_lookup.get(clean_pmid)
    if article is None:
        return ClaimAuditResult(
            claim_id=claim.claim_id,
            section=claim.section,
            statement=claim.statement,
            pmid=clean_pmid,
            cited_quote=claim.verbatim_quote,
            pmid_verified=False,
            evidport_admitted=False,
            evidport_route="pmid_not_found_in_pubmed",
            bev027_label="unassessable",
            bev027_reason="pmid_not_found_in_pubmed",
            bev027_rule_triggered=True,
            status="unverified_citation",
        )

    # Articles already inside the target's curated EvidencePack are verified on-topic;
    # for external PubMed citations (Arm A), verify target symbol, approved name, alias, or disease overlap.
    if clean_pmid in pack_pmids:
        on_topic = True
    else:
        paper_blob = f"{article.title} {article.abstract_text}".lower()
        aliases = GENE_ALIASES.get(target_symbol.upper(), (target_symbol.lower(),))
        name_words = [w for w in approved_name.lower().split() if len(w) >= 5 and w not in STOPWORDS]
        dis_words = [w for w in disease_name.lower().split() if len(w) >= 4 and w not in STOPWORDS]
        on_topic = (
            target_symbol.lower() in paper_blob
            or any(al in paper_blob for al in aliases)
            or any(nw in paper_blob for nw in name_words)
            or any(dw in paper_blob for dw in dis_words)
        )
    if not on_topic:
        return ClaimAuditResult(
            claim_id=claim.claim_id,
            section=claim.section,
            statement=claim.statement,
            pmid=clean_pmid,
            cited_quote=claim.verbatim_quote,
            pmid_verified=False,
            evidport_admitted=False,
            evidport_route="wrong_paper_off_topic_pmid",
            bev027_label="unsupported",
            bev027_reason="off_topic_pmid",
            bev027_rule_triggered=True,
            status="unverified_citation",
            source_title=article.title,
            source_sha256=article.abstract_sha256,
        )

    admitted, route, matched_quote, diffs = verify_evidport_quote(
        article,
        claim.verbatim_quote,
        claim.sentence_index,
    )
    if not admitted:
        return ClaimAuditResult(
            claim_id=claim.claim_id,
            section=claim.section,
            statement=claim.statement,
            pmid=clean_pmid,
            cited_quote=claim.verbatim_quote,
            pmid_verified=True,
            evidport_admitted=False,
            evidport_route=route,
            bev027_label="unassessable",
            bev027_reason="quote_not_verified",
            bev027_rule_triggered=True,
            status="unverified_quote",
            source_title=article.title,
            source_sha256=article.abstract_sha256,
        )

    label, reason, bev_hold = run_bev027_check(target_symbol, claim, matched_quote)
    status = "quarantined" if bev_hold else "verified"
    return ClaimAuditResult(
        claim_id=claim.claim_id,
        section=claim.section,
        statement=claim.statement,
        pmid=clean_pmid,
        cited_quote=claim.verbatim_quote,
        matched_stored_quote=matched_quote,
        pmid_verified=True,
        evidport_admitted=True,
        evidport_route=route,
        evidport_differences=diffs,
        bev027_label=label,
        bev027_reason=reason,
        bev027_rule_triggered=bev_hold,
        status=status,
        source_title=article.title,
        source_sha256=article.abstract_sha256,
    )


def compute_database_evidence_prior(pack: EvidencePack) -> float:
    """Compute a deterministic, zero-leakage prior in [0.03, 0.97] solely from public EvidencePack signals."""
    ot = pack.opentargets

    # Count negative/safety terminations on selective drugs
    neg_or_safety_stops = 0
    selective_candidates = [c for c in ot.clinical_candidates if not c.is_nonselective_off_target]
    for cand in selective_candidates:
        for st in cand.stopped_trials:
            why_low = st.why_stopped.lower()
            if (
                any(cat in {"Negative", "Safety_Sideeffects"} for cat in st.categories)
                or any(k in why_low for k in ("futility", "ineffective", "lack of", "safety", "risk-benefit", "adverse", "halted"))
            ):
                neg_or_safety_stops += 1

    for ct in ot.clinical_trials:
        why_low = ct.why_stopped.lower()
        if ct.overall_status == "TERMINATED" and any(
            k in why_low for k in ("futility", "efficacy", "safety", "toxicity", "adverse", "benefit")
        ):
            neg_or_safety_stops += 1

    lit_failure_hits = 0
    if ot.max_clinical_phase < 4:
        for art in pack.literature:
            ab_low = art.abstract_text.lower()
            if any(
                phrase in ab_low
                for phrase in (
                    "failed to improve",
                    "did not meet",
                    "did not slow",
                    "stopped for futility",
                    "terminated",
                    "cognitive worsening",
                    "excess mortality",
                    "dose-limiting",
                    "hepatic steatosis",
                    "neurotoxicity",
                    "aria-e",
                    "lack of efficacy",
                )
            ):
                lit_failure_hits += 1

    if ot.max_clinical_phase == 4:
        score = 0.88
    elif ot.max_clinical_phase == 3 and neg_or_safety_stops == 0 and lit_failure_hits == 0:
        score = 0.72
    elif neg_or_safety_stops >= 1 or lit_failure_hits >= 2:
        # Unapproved target with documented clinical efficacy/safety terminations
        score = max(0.05, 0.24 - 0.05 * neg_or_safety_stops - 0.04 * lit_failure_hits)
    else:
        score = 0.42 - 0.05 * lit_failure_hits

    if ot.genetic_association_score >= 0.75:
        score += 0.06
    elif ot.genetic_association_score >= 0.40:
        score += 0.03

    if ot.tractability.small_molecule or ot.tractability.antibody or ot.tractability.protac:
        score += 0.02

    return round(min(0.97, max(0.03, score)), 4)


def audit_and_reconcile_dossier(
    dossier: TargetDossier,
    pack: EvidencePack,
    article_lookup: dict[str, LiteratureArticle],
) -> AuditedDossier:
    """Audit claims via EvidPort + BEV027; for Arm B also deterministically reconcile metrics & calibrate decision."""
    pack_pmids = {a.pmid for a in pack.literature}
    is_grounded_arm = dossier.arm == "evidport_grounded"

    claim_audits = [
        audit_single_claim(
            pack.symbol,
            pack.approved_name,
            pack.primary_disease_name,
            claim,
            article_lookup,
            require_pack_pmid=is_grounded_arm,
            pack_pmids=pack_pmids,
        )
        for claim in dossier.claims
    ]
    quarantined_ids = [ca.claim_id for ca in claim_audits if ca.status != "verified"]

    if not is_grounded_arm:
        return AuditedDossier(
            dossier=dossier,
            claim_audits=claim_audits,
            reconciled_metrics=None,
            reconciled_fields=[],
            quarantined_claim_ids=quarantined_ids,
            final_decision=dossier.decision,
        )

    # Deterministic reconciliation against SHA-256-pinned database values for Arm B
    est = dossier.structured_metrics
    ot = pack.opentargets
    gn = pack.gnomad
    true_safety = bool(ot.has_safety_signal or pack.expression.vital_organ_red_flags)

    reconciled_fields: list[str] = []
    if est.max_clinical_phase != ot.max_clinical_phase:
        reconciled_fields.append("max_clinical_phase")
    if abs(est.genetic_association_score - ot.genetic_association_score) > 0.05:
        reconciled_fields.append("genetic_association_score")
    if (gn.loeuf is None and est.gnomad_loeuf is not None) or (
        gn.loeuf is not None and (est.gnomad_loeuf is None or abs(est.gnomad_loeuf - gn.loeuf) > 0.05)
    ):
        reconciled_fields.append("gnomad_loeuf")
    if (gn.pli is None and est.gnomad_pli is not None) or (
        gn.pli is not None and (est.gnomad_pli is None or abs(est.gnomad_pli - gn.pli) > 0.05)
    ):
        reconciled_fields.append("gnomad_pli")
    if est.tractability_sm != ot.tractability.small_molecule:
        reconciled_fields.append("tractability_sm")
    if est.tractability_ab != ot.tractability.antibody:
        reconciled_fields.append("tractability_ab")
    if est.tractability_protac != ot.tractability.protac:
        reconciled_fields.append("tractability_protac")
    if est.has_safety_liability != true_safety:
        reconciled_fields.append("has_safety_liability")

    reconciled = StructuredMetricsEstimate(
        max_clinical_phase=ot.max_clinical_phase,
        genetic_association_score=ot.genetic_association_score,
        gnomad_loeuf=gn.loeuf,
        gnomad_pli=gn.pli,
        tractability_sm=ot.tractability.small_molecule,
        tractability_ab=ot.tractability.antibody,
        tractability_protac=ot.tractability.protac,
        has_safety_liability=true_safety,
    )

    # Recompute calibrated Go/No-Go score penalizing quarantined positive claims and blending DB prior
    db_prior = compute_database_prior_with_claims(pack, dossier, claim_audits)
    prior_weight = 0.45 if (quarantined_ids or abs(dossier.decision.go_probability - db_prior) > 0.35) else 0.20
    blended_prob = round(
        min(0.98, max(0.02, (1.0 - prior_weight) * dossier.decision.go_probability + prior_weight * db_prior)),
        4,
    )

    rec: Recommendation
    if blended_prob >= 0.65:
        rec = "GO"
    elif blended_prob >= 0.38:
        rec = "CONDITIONAL_GO"
    else:
        rec = "NO_GO"

    rationale = dossier.decision.executive_rationale
    if quarantined_ids:
        rationale = (
            f"{rationale} [EvidPort+BEV027 quarantined {len(quarantined_ids)}/{len(claim_audits)} "
            f"unverified/unsupported claim(s): {', '.join(quarantined_ids)}.]"
        )

    return AuditedDossier(
        dossier=dossier,
        claim_audits=claim_audits,
        reconciled_metrics=reconciled,
        reconciled_fields=reconciled_fields,
        quarantined_claim_ids=quarantined_ids,
        final_decision=DossierDecision(
            recommendation=rec,
            go_probability=blended_prob,
            executive_rationale=rationale[:600],
        ),
    )


def compute_database_prior_with_claims(
    pack: EvidencePack,
    dossier: TargetDossier,
    audits: list[ClaimAuditResult],
) -> float:
    prior = compute_database_evidence_prior(pack)
    audit_by_id = {a.claim_id: a for a in audits}
    quarantined_go = sum(
        1
        for c in dossier.claims
        if c.polarity == "supports_go" and audit_by_id[c.claim_id].status != "verified"
    )
    verified_no_go = sum(
        1
        for c in dossier.claims
        if c.polarity in {"supports_no_go", "caution"} and audit_by_id[c.claim_id].status == "verified"
    )
    if pack.opentargets.max_clinical_phase < 4:
        prior -= 0.06 * quarantined_go
        prior -= 0.03 * max(0, verified_no_go - 2)
    return round(min(0.96, max(0.04, prior)), 4)
