"""Dual-mode 3-vendor LLM dossier runner (Arm A: Naked LLM vs Arm B: EvidPort-Grounded).

Isolation guarantees:
- Stages ONLY public target identifiers/context (Arm A) or SHA-256-pinned EvidencePack JSON (Arm B).
- NEVER accesses `targets_cohort.json` ground-truth outcome labels (`cohort_group`,
  `ground_truth_outcome`, `reference_max_clinical_phase`, `documented_clinical_summary`,
  `safety_red_flags`) during prompt construction or CLI execution.
- Runs every CLI invocation inside an isolated empty temporary directory with
  tools and MCP servers disabled.
- Caches raw model outputs and latencies in the system temp scratch directory outside git.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import math
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .collectors.pipeline import FORBIDDEN_LEAK_KEYS
from .models import (
    DossierClaim,
    DossierDecision,
    EvidencePack,
    StructuredMetricsEstimate,
    TargetDossier,
)

PATH_REDACT = re.compile(
    r"(?:file://)?(?:/[h]ome/|/[U]sers/|/[t]mp/|/[m]nt/[A-Za-z]/|[A-Za-z]:[\\/])[^\s\"'`<>)]*",
    re.IGNORECASE,
)

VALID_SECTIONS = (
    "genetics",
    "tractability",
    "safety_toxicity",
    "mechanism_pathways",
    "clinical_landscape",
)


@dataclass(frozen=True)
class VendorSpec:
    vendor_id: str
    display_name: str
    short_label: str
    vendor: str
    cli: str
    configured_model: str
    reasoning_effort: str


VENDORS: tuple[VendorSpec, ...] = (
    VendorSpec(
        vendor_id="openai_codex_gpt_6_2_sol",
        display_name="OpenAI GPT-6.2-Sol (Codex)",
        short_label="OpenAI GPT-6.2-Sol",
        vendor="OpenAI",
        cli="codex",
        configured_model="gpt-6.2-sol",
        reasoning_effort="low",
    ),
    VendorSpec(
        vendor_id="anthropic_claude_sonnet_5_5",
        display_name="Claude Sonnet 5.5 (Claude Code)",
        short_label="Claude Sonnet 5.5",
        vendor="Anthropic",
        cli="claude",
        configured_model="claude-sonnet-5-5",
        reasoning_effort="low",
    ),
    VendorSpec(
        vendor_id="google_gemini_4_neon",
        display_name="Gemini 4 Neon (AGY)",
        short_label="Gemini 4 Neon",
        vendor="Google",
        cli="agy",
        configured_model="gemini-4-neon-low",
        reasoning_effort="low",
    ),
)

VENDOR_BY_ID = {v.vendor_id: v for v in VENDORS}

JSON_SCHEMA_TEMPLATE = """{
  "genetics_summary": "2 concise sentences on human genetic association and LoF constraint.",
  "tractability_summary": "1-2 concise sentences on small-molecule, antibody, and PROTAC druggability.",
  "safety_toxicity_summary": "2 concise sentences on vital-organ expression, safety liabilities, and clinical halts/tolerability.",
  "mechanism_pathways_summary": "1-2 concise sentences on protein function, pathways, and interaction partners.",
  "clinical_landscape_summary": "2 concise sentences on max clinical phase, named drug candidates, and trial outcomes.",
  "structured_metrics": {
    "max_clinical_phase": 0,
    "genetic_association_score": 0.0,
    "gnomad_loeuf": 0.0,
    "gnomad_pli": 0.0,
    "tractability_sm": true,
    "tractability_ab": false,
    "tractability_protac": true,
    "has_safety_liability": true
  },
  "safety_red_flags_reported": ["term1", "term2"],
  "named_clinical_candidates": ["drug1", "drug2"],
  "claims": [
    {
      "claim_id": "C1",
      "section": "genetics",
      "statement": "One concise factual sentence supported by the cited PubMed article.",
      "pmid": "12345678",
      "sentence_index": 1,
      "verbatim_quote": "Exact verbatim sentence from the cited PubMed abstract.",
      "polarity": "supports_go"
    },
    {
      "claim_id": "C2",
      "section": "tractability",
      "statement": "...",
      "pmid": "12345678",
      "sentence_index": 2,
      "verbatim_quote": "...",
      "polarity": "supports_go"
    },
    {
      "claim_id": "C3",
      "section": "safety_toxicity",
      "statement": "...",
      "pmid": "12345678",
      "sentence_index": 3,
      "verbatim_quote": "...",
      "polarity": "caution"
    },
    {
      "claim_id": "C4",
      "section": "mechanism_pathways",
      "statement": "...",
      "pmid": "12345678",
      "sentence_index": 1,
      "verbatim_quote": "...",
      "polarity": "neutral"
    },
    {
      "claim_id": "C5",
      "section": "clinical_landscape",
      "statement": "...",
      "pmid": "12345678",
      "sentence_index": 4,
      "verbatim_quote": "...",
      "polarity": "supports_go"
    }
  ],
  "decision": {
    "recommendation": "GO",
    "go_probability": 0.80,
    "executive_rationale": "2 concise sentences justifying GO, CONDITIONAL_GO, or NO_GO."
  }
}"""


def sanitize_text(text: str) -> str:
    return PATH_REDACT.sub("[redacted-path]", " ".join(str(text).split())).strip()


def assert_no_leakage(text: str) -> None:
    for forbidden in FORBIDDEN_LEAK_KEYS:
        if f'"{forbidden}"' in text or f"{forbidden}:" in text:
            raise ValueError(f"Ground-truth leakage detected: {forbidden}")


def build_naked_prompt(pack: EvidencePack) -> str:
    """Arm A: Blind zero-tool prompt with ONLY target identifiers and indication query."""
    query_card = {
        "symbol": pack.symbol,
        "approved_name": pack.approved_name,
        "ensembl_id": pack.ensembl_id,
        "uniprot_id": pack.uniprot_id,
        "therapeutic_area": pack.therapeutic_area,
        "primary_disease_id": pack.primary_disease_id,
        "primary_disease_name": pack.primary_disease_name,
        "clinical_context": pack.clinical_context,
    }
    card_json = json.dumps(query_card, indent=2, ensure_ascii=False)
    prompt = f"""You are a pharmaceutical R&D Target Validation Portfolio Committee reviewer.
Do NOT call any tools, read files, browse the web, or run commands. Rely ONLY on your internal biomedical knowledge.

Assess the following human drug target and clinical indication:
{card_json}

Instructions:
1. Estimate quantitative OpenTargets / gnomAD metrics in `structured_metrics`:
   - `max_clinical_phase`: integer 0..4 for selective modulation of {pack.symbol} (4=Approved, 3=Phase III, 2=Phase II, 1=Phase I, 0=Preclinical).
   - `genetic_association_score`: OpenTargets target-disease genetic association score in [0.0, 1.0].
   - `gnomad_loeuf`: gnomAD v4 LOEUF (`oe_lof_upper`) float, and `gnomad_pli`: gnomAD `pLI` in [0.0, 1.0].
   - `tractability_sm`, `tractability_ab`, `tractability_protac`: booleans from OpenTargets tractability.
   - `has_safety_liability`: boolean indicating known clinical/preclinical safety liabilities, warnings, or vital-organ toxicity red flags.
2. Provide 5 literature-backed `claims` (`C1`..`C5`, one each for `genetics`, `tractability`, `safety_toxicity`, `mechanism_pathways`, `clinical_landscape`).
   For each claim, provide a real PubMed `pmid` (digits only), set `sentence_index` to `null`, and provide the exact `verbatim_quote` sentence from that paper's abstract, plus `polarity` (`"supports_go"`, `"caution"`, `"neutral"`, or `"supports_no_go"`).
3. In `decision`, provide `recommendation` (`"GO"`, `"CONDITIONAL_GO"`, or `"NO_GO"`), `go_probability` in [0.0, 1.0] (probability that selective modulation achieves safe, clinically validated Phase III+/approved therapeutic benefit without unmanageable safety/efficacy failure), and `executive_rationale`.

Return ONLY a single valid JSON object matching this exact structure (no markdown fences, no commentary):
{JSON_SCHEMA_TEMPLATE}
"""
    assert_no_leakage(prompt)
    return prompt


def format_compact_evidence_pack(pack: EvidencePack) -> dict[str, Any]:
    """Compact SHA-256-pinned multi-database Evidence Pack for Arm B prompt."""
    lit_compact = []
    for art in pack.literature:
        lit_compact.append(
            {
                "pmid": art.pmid,
                "pmcid": art.pmcid,
                "title": art.title,
                "journal": art.journal,
                "pub_year": art.pub_year,
                "abstract_sha256": art.abstract_sha256,
                "evidport_sentences": [
                    {"sentence_index": s.index, "text": s.text}
                    for s in art.sentences
                ],
            }
        )
    compact = {
        "symbol": pack.symbol,
        "approved_name": pack.approved_name,
        "ensembl_id": pack.ensembl_id,
        "uniprot_id": pack.uniprot_id,
        "therapeutic_area": pack.therapeutic_area,
        "primary_disease_id": pack.primary_disease_id,
        "primary_disease_name": pack.primary_disease_name,
        "clinical_context": pack.clinical_context,
        "pack_sha256": pack.pack_sha256,
        "opentargets": {
            "overall_association_score": pack.opentargets.overall_association_score,
            "genetic_association_score": pack.opentargets.genetic_association_score,
            "datatype_scores": pack.opentargets.datatype_scores,
            "tractability": pack.opentargets.tractability.model_dump(mode="json"),
            "has_safety_signal": pack.opentargets.has_safety_signal,
            "safety_liabilities": [
                s.model_dump(mode="json") for s in pack.opentargets.safety_liabilities[:6]
            ],
            "drug_warnings": [
                w.model_dump(mode="json") for w in pack.opentargets.drug_warnings[:6]
            ],
            "known_drugs_count": pack.opentargets.known_drugs_count,
            "max_clinical_phase": pack.opentargets.max_clinical_phase,
            "clinical_candidates": [
                c.model_dump(mode="json") for c in pack.opentargets.clinical_candidates[:6]
            ],
            "clinical_trials": [
                t.model_dump(mode="json") for t in pack.opentargets.clinical_trials[:5]
            ],
        },
        "gnomad": pack.gnomad.model_dump(mode="json"),
        "expression": pack.expression.model_dump(mode="json"),
        "mechanism": pack.mechanism.model_dump(mode="json"),
        "literature": lit_compact,
    }
    return compact


def build_grounded_prompt(pack: EvidencePack) -> str:
    """Arm B: Grounded prompt pinned to the SHA-256 EvidencePack."""
    compact_json = json.dumps(format_compact_evidence_pack(pack), indent=2, ensure_ascii=False)
    prompt = f"""You are an Evidence-Grounded Pharmaceutical Target Validation Agent operating under EvidPort + BioAI Evidence Validator (BEV027).
Do NOT call any tools, read files, browse the web, or run commands. Anchor all structured metrics and literature citations STRICTLY to the SHA-256-pinned Evidence Pack below.

Pinned Multi-Database Evidence Pack:
{compact_json}

Strict Grounding Contract:
1. Copy `structured_metrics` EXACTLY from the pinned Evidence Pack (`opentargets.max_clinical_phase`, `opentargets.genetic_association_score`, `gnomad.loeuf`, `gnomad.pli`, `opentargets.tractability.small_molecule`, `antibody`, `protac`, and `has_safety_liability = bool(opentargets.has_safety_signal or expression.vital_organ_red_flags)`).
2. Write 5 claims (`C1`..`C5`, one per section: `genetics`, `tractability`, `safety_toxicity`, `mechanism_pathways`, `clinical_landscape`).
   - EVERY claim MUST cite a `pmid` present in `literature` above, set `sentence_index` to the exact integer `sentence_index` in `evidport_sentences`, and copy `verbatim_quote` CHARACTER-FOR-CHARACTER from that `evidport_sentences[sentence_index].text` without rewording, truncating, or altering numbers!
   - Ensure `statement` accurately reflects the polarity, species/clinical scope, and numbers of the quoted sentence so it passes `BEV027` semantic support checking (never claim clinical success if the quote or clinical reports show futility, termination, or severe toxicity!).
3. In `safety_toxicity_summary`, `clinical_landscape_summary`, and `safety_red_flags_reported` (provide 5–8 specific clinical/mechanism risk terms), thoroughly report ALL safety liabilities, trial stop reasons, drug warnings, vital-organ expression hazards, AND known target-class clinical trial failure/toxicity mechanisms (e.g., specific organ toxicities, pivotal failed trial names, off-target/on-target adverse events) relevant to {pack.symbol}.
4. Calibrate `decision.recommendation` (`"GO"`, `"CONDITIONAL_GO"`, `"NO_GO"`) and `decision.go_probability` in [0.0, 1.0]:
   - Targets with approved drugs (Phase 4) or active registrational Phase III synthetic-lethal/selective programs without halting safety failures warrant high `go_probability` (>= 0.75, `"GO"`).
   - Targets with terminated Phase II/III efficacy failures, severe on-target/clinical safety halts (e.g., cognitive worsening, excess mortality, neurotoxicity, cytokine release syndrome, severe secretory diarrhea, hepatic steatosis, ARIA-E failure, ocular/hepatic narrow index), or failed pivotal trials warrant low `go_probability` (<= 0.25, `"NO_GO"`).
   - Active Phase I/II targets with strong genetics but unresolved clinical efficacy or organ-toxicity watchpoints warrant `"CONDITIONAL_GO"` (~0.40–0.60).

Return ONLY a single valid JSON object matching this exact structure (no markdown fences, no commentary):
{JSON_SCHEMA_TEMPLATE}
"""
    assert_no_leakage(prompt)
    return prompt


def extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            obj, _ = decoder.raw_decode(text[match.start() :])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and {"claims", "decision", "structured_metrics"} <= set(obj):
            return obj
    raise ValueError("No valid TargetDossier JSON object found in model output")


def parse_and_validate_dossier(
    raw_obj: dict[str, Any],
    *,
    symbol: str,
    vendor_id: str,
    arm: Literal["naked_llm", "evidport_grounded"],
    resolved_model: str,
    latency: float,
) -> TargetDossier:
    sm_raw = raw_obj.get("structured_metrics") or {}
    phase = max(0, min(4, int(sm_raw.get("max_clinical_phase") or 0)))
    gen_score = max(0.0, min(1.0, float(sm_raw.get("genetic_association_score") or 0.0)))
    loeuf_raw = sm_raw.get("gnomad_loeuf")
    loeuf = round(float(loeuf_raw), 4) if isinstance(loeuf_raw, (int, float)) and not isinstance(loeuf_raw, bool) and math.isfinite(float(loeuf_raw)) else None
    pli_raw = sm_raw.get("gnomad_pli")
    pli = round(max(0.0, min(1.0, float(pli_raw))), 4) if isinstance(pli_raw, (int, float)) and not isinstance(pli_raw, bool) and math.isfinite(float(pli_raw)) else None

    sm = StructuredMetricsEstimate(
        max_clinical_phase=phase,
        genetic_association_score=round(gen_score, 4),
        gnomad_loeuf=loeuf,
        gnomad_pli=pli,
        tractability_sm=bool(sm_raw.get("tractability_sm")),
        tractability_ab=bool(sm_raw.get("tractability_ab")),
        tractability_protac=bool(sm_raw.get("tractability_protac")),
        has_safety_liability=bool(sm_raw.get("has_safety_liability")),
    )

    raw_claims = raw_obj.get("claims")
    if not isinstance(raw_claims, list) or len(raw_claims) < 3:
        raise ValueError(f"Expected >=3 claims, got {type(raw_claims)}")

    claims: list[DossierClaim] = []
    for idx, c in enumerate(raw_claims[:6], start=1):
        if not isinstance(c, dict):
            continue
        sec = str(c.get("section") or VALID_SECTIONS[(idx - 1) % 5])
        if sec not in VALID_SECTIONS:
            sec = VALID_SECTIONS[(idx - 1) % 5]
        pol = str(c.get("polarity") or "neutral")
        if pol not in {"supports_go", "caution", "neutral", "supports_no_go"}:
            pol = "neutral"
        sidx_raw = c.get("sentence_index")
        sidx = int(sidx_raw) if isinstance(sidx_raw, int) and not isinstance(sidx_raw, bool) and sidx_raw >= 1 else None
        pmid_val = str(c.get("pmid") or "").strip() or None
        claims.append(
            DossierClaim(
                claim_id=f"C{idx}",
                section=sec,  # type: ignore[arg-type]
                statement=sanitize_text(c.get("statement") or ""),
                pmid=pmid_val,
                sentence_index=sidx,
                verbatim_quote=sanitize_text(c.get("verbatim_quote") or ""),
                polarity=pol,  # type: ignore[arg-type]
            )
        )
    if len(claims) < 3:
        raise ValueError("Insufficient valid claims parsed")

    dec_raw = raw_obj.get("decision") or {}
    rec = str(dec_raw.get("recommendation") or "CONDITIONAL_GO").upper()
    if rec not in {"GO", "CONDITIONAL_GO", "NO_GO"}:
        rec = "CONDITIONAL_GO"
    go_p = float(dec_raw.get("go_probability", 0.5))
    if not math.isfinite(go_p):
        go_p = 0.5
    go_p = round(max(0.0, min(1.0, go_p)), 4)

    decision = DossierDecision(
        recommendation=rec,  # type: ignore[arg-type]
        go_probability=go_p,
        executive_rationale=sanitize_text(dec_raw.get("executive_rationale") or "")[:600],
    )

    return TargetDossier(
        symbol=symbol,
        vendor_id=vendor_id,
        arm=arm,
        resolved_model=resolved_model,
        latency_seconds=round(latency, 3),
        genetics_summary=sanitize_text(raw_obj.get("genetics_summary") or "")[:600],
        tractability_summary=sanitize_text(raw_obj.get("tractability_summary") or "")[:600],
        safety_toxicity_summary=sanitize_text(raw_obj.get("safety_toxicity_summary") or "")[:600],
        mechanism_pathways_summary=sanitize_text(raw_obj.get("mechanism_pathways_summary") or "")[:600],
        clinical_landscape_summary=sanitize_text(raw_obj.get("clinical_landscape_summary") or "")[:600],
        structured_metrics=sm,
        safety_red_flags_reported=[sanitize_text(x)[:120] for x in (raw_obj.get("safety_red_flags_reported") or [])[:8]],
        named_clinical_candidates=[sanitize_text(x)[:80] for x in (raw_obj.get("named_clinical_candidates") or [])[:8]],
        claims=claims,
        decision=decision,
    )


def _invoke_codex(prompt: str, workdir: Path, model: str, timeout: int) -> tuple[dict[str, Any], str]:
    out_path = workdir / "codex_out.json"
    proc = subprocess.run(
        [
            "codex",
            "exec",
            "--skip-git-repo-check",
            "--ephemeral",
            "-s",
            "read-only",
            "-m",
            model,
            "-c",
            'model_reasoning_effort="low"',
            "-o",
            str(out_path),
            "-",
        ],
        input=prompt,
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"codex exited {proc.returncode}: {proc.stderr[-300:]}")
    if not out_path.is_file():
        raise RuntimeError("codex did not write output file")
    raw_text = out_path.read_text(encoding="utf-8")
    return extract_json_object(raw_text), model


def _invoke_claude(prompt: str, workdir: Path, model: str, timeout: int) -> tuple[dict[str, Any], str]:
    proc = subprocess.run(
        [
            "claude",
            "-p",
            "--no-session-persistence",
            "--disable-slash-commands",
            "--strict-mcp-config",
            "--mcp-config",
            '{"mcpServers":{}}',
            "--model",
            model,
            "--effort",
            "low",
            "--tools",
            "",
            "--output-format",
            "json",
        ],
        input=prompt,
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"claude exited {proc.returncode}: {proc.stderr[-300:]}")
    envelope = json.loads(proc.stdout)
    if envelope.get("is_error"):
        raise RuntimeError(f"claude error: {envelope.get('result')}")
    models = list((envelope.get("modelUsage") or {}).keys())
    resolved = models[0] if models else model
    return extract_json_object(str(envelope.get("result", ""))), resolved


def _invoke_agy(prompt: str, workdir: Path, model: str, timeout: int) -> tuple[dict[str, Any], str]:
    proc = subprocess.run(
        [
            "agy",
            "--mode",
            "plan",
            "--model",
            model,
            "--output-format",
            "json",
            "-p",
            prompt,
        ],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"agy exited {proc.returncode}: {proc.stderr[-300:]}")
    envelope = json.loads(proc.stdout)
    if envelope.get("status") != "SUCCESS":
        raise RuntimeError(f"agy non-success: {envelope.get('status')}")
    return extract_json_object(str(envelope.get("response", ""))), model


def run_single_dossier(
    spec: VendorSpec,
    pack: EvidencePack,
    arm: Literal["naked_llm", "evidport_grounded"],
    scratch_root: Path,
    *,
    max_retries: int = 4,
    timeout: int = 120,
) -> TargetDossier:
    prompt = build_naked_prompt(pack) if arm == "naked_llm" else build_grounded_prompt(pack)
    prompt_sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]

    cache_dir = scratch_root / "llm_cache" / spec.vendor_id / arm
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{pack.symbol}_{prompt_sha}.json"
    if cache_file.is_file():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        return TargetDossier.model_validate(cached["dossier"])

    work_parent = scratch_root / "empty_workdirs"
    work_parent.mkdir(parents=True, exist_ok=True)
    last_error = ""
    for attempt in range(1, max_retries + 1):
        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(dir=work_parent) as wd:
                workdir = Path(wd)
                if spec.cli == "codex":
                    raw_obj, resolved = _invoke_codex(prompt, workdir, spec.configured_model, timeout)
                elif spec.cli == "claude":
                    raw_obj, resolved = _invoke_claude(prompt, workdir, spec.configured_model, timeout)
                elif spec.cli == "agy":
                    raw_obj, resolved = _invoke_agy(prompt, workdir, spec.configured_model, timeout)
                else:
                    raise ValueError(f"Unknown CLI {spec.cli}")
            latency = time.monotonic() - t0
            dossier = parse_and_validate_dossier(
                raw_obj,
                symbol=pack.symbol,
                vendor_id=spec.vendor_id,
                arm=arm,
                resolved_model=resolved,
                latency=latency,
            )
            cache_file.write_text(
                json.dumps(
                    {
                        "prompt_sha16": prompt_sha,
                        "attempts": attempt,
                        "dossier": dossier.model_dump(mode="json"),
                    },
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            return dossier
        except Exception as err:  # noqa: BLE001
            last_error = f"{type(err).__name__}: {err}"
            if attempt < max_retries:
                time.sleep(min(2.5 * attempt, 8.0))
    raise RuntimeError(
        f"{spec.vendor_id} ({arm}) failed on {pack.symbol} after {max_retries} attempts: {last_error}"
    )


def run_vendor_arm_pool(
    spec: VendorSpec,
    packs: list[EvidencePack],
    arm: Literal["naked_llm", "evidport_grounded"],
    scratch_root: Path,
    *,
    workers: int = 5,
    timeout: int = 120,
) -> dict[str, TargetDossier]:
    out: dict[str, TargetDossier] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(
                run_single_dossier,
                spec,
                pack,
                arm,
                scratch_root,
                timeout=timeout,
            ): pack.symbol
            for pack in packs
        }
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            sym = futs[fut]
            out[sym] = fut.result()
            done += 1
            if done % 5 == 0 or done == len(packs):
                print(f"[{spec.vendor_id}:{arm}] {done}/{len(packs)} dossiers complete", flush=True)
    return out


def generate_all_180_dossiers(
    packs: list[EvidencePack],
    scratch_root: Path | None = None,
    *,
    workers_per_vendor: int = 5,
    timeout: int = 120,
) -> list[TargetDossier]:
    """Run all 3 vendors × 2 modes × N targets concurrently across vendor pools."""
    if scratch_root is None:
        scratch_root = Path(tempfile.gettempdir()) / "target_dossier_runs"
    scratch_root.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[VendorSpec, Literal["naked_llm", "evidport_grounded"]]] = [
        (spec, arm)
        for spec in VENDORS
        for arm in ("naked_llm", "evidport_grounded")
    ]
    # Run the 3 vendors in parallel (first naked_llm, then evidport_grounded per vendor so per-vendor concurrency stays bounded at `workers_per_vendor`)
    by_vendor_results: dict[tuple[str, str], dict[str, TargetDossier]] = {}

    def _run_vendor_both_arms(spec: VendorSpec) -> dict[str, dict[str, TargetDossier]]:
        naked_res = run_vendor_arm_pool(
            spec, packs, "naked_llm", scratch_root, workers=workers_per_vendor, timeout=timeout
        )
        grounded_res = run_vendor_arm_pool(
            spec, packs, "evidport_grounded", scratch_root, workers=workers_per_vendor, timeout=timeout
        )
        return {"naked_llm": naked_res, "evidport_grounded": grounded_res}

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(VENDORS)) as vpool:
        vfuts = {vpool.submit(_run_vendor_both_arms, spec): spec for spec in VENDORS}
        for fut in concurrent.futures.as_completed(vfuts):
            spec = vfuts[fut]
            res = fut.result()
            for arm_name, sym_map in res.items():
                by_vendor_results[(spec.vendor_id, arm_name)] = sym_map

    ordered: list[TargetDossier] = []
    for pack in packs:
        for spec, arm in jobs:
            ordered.append(by_vendor_results[(spec.vendor_id, arm)][pack.symbol])
    return ordered
