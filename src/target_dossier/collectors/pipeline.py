"""Orchestrates parallel evidence pack collection and SHA-256 manifest generation."""

from __future__ import annotations

import concurrent.futures
import json
import tempfile
from pathlib import Path

from ..models import EvidencePack, TargetCohortFile, TargetCohortItem
from .gnomad import collect_gnomad
from .hpa import collect_hpa_expression
from .http_cache import CachedHttpClient, canonical_sha256
from .opentargets import collect_opentargets
from .uniprot_string import collect_mechanism

FORBIDDEN_LEAK_KEYS = {
    "cohort_group",
    "ground_truth_outcome",
    "reference_max_clinical_phase",
    "documented_clinical_summary",
    "safety_red_flags",
}


def load_cohort(cohort_path: Path) -> TargetCohortFile:
    raw = json.loads(cohort_path.read_text(encoding="utf-8"))
    return TargetCohortFile.model_validate(raw)


def collect_single_target_pack(
    target: TargetCohortItem,
    raw_cache_dir: Path,
) -> EvidencePack:
    try:
        from .europepmc import collect_literature
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Missing optional grounding dependency. Install with `pip install 'target-dossier-bench[grounding]'`."
        ) from exc

    client = CachedHttpClient(raw_cache_dir)
    ot_block, _ = collect_opentargets(client, target)
    gnomad_block = collect_gnomad(client, target)
    exp_block = collect_hpa_expression(client, target)
    mech_block = collect_mechanism(client, target)
    lit_articles = collect_literature(client, target, max_articles=6)
    if len(lit_articles) < 3:
        raise RuntimeError(f"{target.symbol}: expected >=3 verified PubMed/EPMC articles, got {len(lit_articles)}")

    pack = EvidencePack(
        symbol=target.symbol,
        approved_name=target.approved_name,
        ensembl_id=target.ensembl_id,
        uniprot_id=target.uniprot_id,
        therapeutic_area=target.therapeutic_area,
        primary_disease_id=target.primary_disease_id,
        primary_disease_name=target.primary_disease_name,
        clinical_context=target.clinical_context,
        opentargets=ot_block,
        gnomad=gnomad_block,
        expression=exp_block,
        mechanism=mech_block,
        literature=lit_articles,
        pack_sha256="",
    )
    payload_no_hash = pack.model_dump(mode="json")
    payload_no_hash.pop("pack_sha256", None)
    # Enforce zero ground-truth leakage in the evidence pack
    serialized_check = json.dumps(payload_no_hash, sort_keys=True)
    for forbidden in FORBIDDEN_LEAK_KEYS:
        if f'"{forbidden}"' in serialized_check:
            raise ValueError(f"Forbidden ground-truth field {forbidden} leaked into EvidencePack")
    pack.pack_sha256 = canonical_sha256(payload_no_hash)
    return pack


def collect_all_packs(
    cohort_path: Path,
    packs_dir: Path,
    raw_cache_dir: Path | None = None,
    *,
    workers: int = 6,
) -> dict[str, EvidencePack]:
    if raw_cache_dir is None:
        raw_cache_dir = Path(tempfile.gettempdir()) / "target_dossier_runs" / "raw_api"
    cohort = load_cohort(cohort_path)
    packs_dir.mkdir(parents=True, exist_ok=True)
    packs: dict[str, EvidencePack] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(collect_single_target_pack, item, raw_cache_dir): item.symbol
            for item in cohort.targets
        }
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            sym = futs[fut]
            pack = fut.result()
            packs[sym] = pack
            out_file = packs_dir / f"{sym}.json"
            out_file.write_text(
                json.dumps(pack.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            done += 1
            if done % 5 == 0 or done == len(cohort.targets):
                print(f"[collect] {done}/{len(cohort.targets)} evidence packs pinned", flush=True)

    ordered_manifest = {
        sym: {
            "pack_sha256": packs[sym].pack_sha256,
            "ensembl_id": packs[sym].ensembl_id,
            "uniprot_id": packs[sym].uniprot_id,
            "primary_disease_id": packs[sym].primary_disease_id,
            "literature_pmids": [a.pmid for a in packs[sym].literature],
        }
        for sym in sorted(packs)
    }
    manifest_file = packs_dir / "manifest.sha256.json"
    manifest_file.write_text(
        json.dumps(
            {
                "pack_count": len(ordered_manifest),
                "manifest_sha256": canonical_sha256(ordered_manifest),
                "packs": ordered_manifest,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return {t.symbol: packs[t.symbol] for t in cohort.targets}
