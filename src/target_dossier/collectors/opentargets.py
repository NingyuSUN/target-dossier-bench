"""OpenTargets Platform GraphQL v4 + ChEMBL + ClinicalTrials.gov v2 collector."""

from __future__ import annotations

from typing import Any

from ..models import (
    ClinicalCandidateRecord,
    ClinicalTrialRegistryRecord,
    DiseaseAssociation,
    DrugWarningRecord,
    OpenTargetsBlock,
    SafetyLiabilityRecord,
    StoppedTrialSummary,
    TargetCohortItem,
    TractabilitySummary,
)
from .http_cache import CachedHttpClient, canonical_sha256

OPENTARGETS_GQL = "https://api.platform.opentargets.org/api/v4/graphql"
CHEMBL_MOLECULE_URL = "https://www.ebi.ac.uk/chembl/api/data/molecule/{chembl_id}.json"
CLINICALTRIALS_URL = "https://clinicaltrials.gov/api/v2/studies"

TARGET_QUERY = """
query TargetPack($ensemblId: String!, $diseaseIds: [String!]) {
  target(ensemblId: $ensemblId) {
    id
    approvedSymbol
    approvedName
    tractability {
      label
      modality
      value
    }
    safetyLiabilities {
      event
      datasource
      biosamples { tissueLabel cellLabel }
      effects { direction dosing }
    }
    associatedDiseases(Bs: $diseaseIds, page: { index: 0, size: 1 }) {
      rows {
        score
        datatypeScores { id score }
        disease { id name }
      }
    }
    topDiseases: associatedDiseases(page: { index: 0, size: 6 }) {
      rows {
        score
        disease { id name }
      }
    }
    drugAndClinicalCandidates {
      count
      rows {
        maxClinicalStage
        drug {
          id
          name
          drugType
          maximumClinicalStage
          mechanismsOfAction {
            rows {
              actionType
              targets { id approvedSymbol }
            }
          }
          drugWarnings {
            warningType
            toxicityClass
            description
          }
        }
        clinicalReports {
          clinicalStage
          trialOverallStatus
          trialStopReasonCategories
          trialWhyStopped
        }
      }
    }
  }
}
"""

STAGE_TO_PHASE: dict[str, int] = {
    "APPROVAL": 4,
    "PHASE_4": 4,
    "PREAPPROVAL": 3,
    "PHASE_3": 3,
    "PHASE_2_3": 3,
    "PHASE_2": 2,
    "PHASE_1_2": 2,
    "PHASE_1": 1,
    "EARLY_PHASE_1": 1,
}

CT_PHASE_MAP: dict[str, int] = {
    "PHASE4": 4,
    "PHASE3": 3,
    "PHASE2": 2,
    "PHASE1": 1,
    "EARLY_PHASE1": 1,
}

# Broad legacy analgesics / pleiotropic agents whose secondary metabolite targets do not validate selective target druggability
BROAD_PLEIOTROPIC_DRUGS = {"ACETAMINOPHEN", "ASPIRIN", "CAFFEINE", "ETHANOL"}


def _stage_to_int(stage: str | None) -> int:
    if not stage:
        return 0
    return STAGE_TO_PHASE.get(stage.upper(), 0)


def collect_opentargets(
    client: CachedHttpClient,
    target: TargetCohortItem,
) -> tuple[OpenTargetsBlock, dict[str, Any]]:
    payload, ot_sha = client.post_graphql(
        "opentargets",
        OPENTARGETS_GQL,
        TARGET_QUERY,
        {"ensemblId": target.ensembl_id, "diseaseIds": [target.primary_disease_id]},
    )
    tdata = payload["data"]["target"]

    # Disease association scores
    assoc_rows = tdata["associatedDiseases"]["rows"]
    overall_score = 0.0
    dt_scores: dict[str, float] = {}
    if assoc_rows:
        overall_score = round(float(assoc_rows[0]["score"]), 4)
        dt_scores = {
            row["id"]: round(float(row["score"]), 4)
            for row in (assoc_rows[0].get("datatypeScores") or [])
        }
    genetic_score = round(
        max(
            [
                dt_scores.get("genetic_association", 0.0),
                dt_scores.get("somatic_mutation", 0.0),
                dt_scores.get("genetic_literature", 0.0),
            ]
        ),
        4,
    )

    top_diseases = [
        DiseaseAssociation(
            disease_id=r["disease"]["id"],
            disease_name=r["disease"]["name"],
            score=round(float(r["score"]), 4),
        )
        for r in tdata["topDiseases"]["rows"][:5]
    ]

    # Tractability
    tract_rows = tdata.get("tractability") or []
    sm_ok = any(r["modality"] == "SM" and r["value"] for r in tract_rows)
    ab_ok = any(r["modality"] == "AB" and r["value"] for r in tract_rows)
    pr_ok = any(r["modality"] == "PR" and r["value"] for r in tract_rows)
    oc_ok = any(r["modality"] == "OC" and r["value"] for r in tract_rows)
    active_labels = [f"{r['modality']}:{r['label']}" for r in tract_rows if r.get("value")]

    # Safety liabilities
    safety_records: list[SafetyLiabilityRecord] = []
    seen_events: set[tuple[str, str]] = set()
    for s in tdata.get("safetyLiabilities") or []:
        ev = (s.get("event") or "").strip()
        ds = (s.get("datasource") or "").strip()
        if not ev or (ev, ds) in seen_events:
            continue
        seen_events.add((ev, ds))
        biosamples = sorted(
            {
                b.get("tissueLabel") or b.get("cellLabel") or ""
                for b in (s.get("biosamples") or [])
                if b.get("tissueLabel") or b.get("cellLabel")
            }
        )
        effects = sorted(
            {
                f"{e.get('direction', '')}:{e.get('dosing', '')}".strip(":")
                for e in (s.get("effects") or [])
                if e.get("direction") or e.get("dosing")
            }
        )
        safety_records.append(
            SafetyLiabilityRecord(
                event=ev,
                datasource=ds,
                biosamples=biosamples[:4],
                effects=effects[:4],
            )
        )

    # Drugs, ChEMBL approval cross-check, drug warnings, and stopped trials
    drug_rows = tdata["drugAndClinicalCandidates"]["rows"]
    known_drugs_count = int(tdata["drugAndClinicalCandidates"]["count"])
    raw_max_phase = 0
    selective_max_phase = 0
    warnings_list: list[DrugWarningRecord] = []
    seen_warnings: set[tuple[str, str, str]] = set()
    candidates: list[ClinicalCandidateRecord] = []
    chembl_shas: list[str] = []

    for row in drug_rows:
        drug = row.get("drug") or {}
        dname = str(drug.get("name") or "UNKNOWN").strip()
        cid = str(drug.get("id") or "").strip()
        dtype = str(drug.get("drugType") or "Unknown")
        ot_stage = str(row.get("maxClinicalStage") or "UNKNOWN")
        phase_num = _stage_to_int(ot_stage)
        raw_max_phase = max(raw_max_phase, phase_num)

        # Verify Phase 4 / APPROVAL claims via ChEMBL molecule record so combo trial partners
        # without regulatory approval (e.g., epacadostat + pembrolizumab) are accurately typed as Phase 3.
        if phase_num == 4 and cid.startswith("CHEMBL"):
            mol, c_sha = client.get_json("chembl", CHEMBL_MOLECULE_URL.format(chembl_id=cid))
            chembl_shas.append(c_sha)
            if mol:
                chembl_max = float(mol.get("max_phase") or 0.0)
                first_app = mol.get("first_approval")
                if first_app is None and chembl_max < 4.0:
                    phase_num = int(chembl_max)
                    ot_stage = f"PHASE_{phase_num}" if phase_num > 0 else "UNKNOWN"

        moa_rows = (drug.get("mechanismsOfAction") or {}).get("rows") or []
        moa_targets = {
            t["approvedSymbol"]
            for m in moa_rows
            for t in (m.get("targets") or [])
            if t.get("approvedSymbol")
        }
        is_off_target = dname.upper() in BROAD_PLEIOTROPIC_DRUGS or (
            bool(moa_targets) and target.symbol not in moa_targets and len(moa_targets) >= 3
        )
        if not is_off_target:
            selective_max_phase = max(selective_max_phase, phase_num)

        for w in drug.get("drugWarnings") or []:
            wtype = str(w.get("warningType") or "Warning")
            tclass = w.get("toxicityClass")
            key = (dname, wtype, str(tclass or ""))
            if key not in seen_warnings and not is_off_target:
                seen_warnings.add(key)
                warnings_list.append(
                    DrugWarningRecord(
                        drug_name=dname,
                        warning_type=wtype,
                        toxicity_class=tclass,
                        description=(w.get("description") or "")[:180] or None,
                    )
                )

        stopped: list[StoppedTrialSummary] = []
        for cr in row.get("clinicalReports") or []:
            cats = cr.get("trialStopReasonCategories") or []
            why = (cr.get("trialWhyStopped") or "").strip()
            status = str(cr.get("trialOverallStatus") or "")
            if status in {"TERMINATED", "WITHDRAWN", "SUSPENDED"} or cats or why:
                stopped.append(
                    StoppedTrialSummary(
                        stage=str(cr.get("clinicalStage") or "UNKNOWN"),
                        status=status or "STOPPED",
                        categories=[str(c) for c in cats],
                        why_stopped=why[:180],
                    )
                )

        candidates.append(
            ClinicalCandidateRecord(
                drug_name=dname,
                chembl_id=cid,
                drug_type=dtype,
                max_stage=ot_stage,
                phase_num=phase_num,
                is_nonselective_off_target=is_off_target,
                stopped_trials=stopped[:4],
            )
        )

    candidates.sort(
        key=lambda c: (not c.is_nonselective_off_target, c.phase_num, len(c.stopped_trials)),
        reverse=True,
    )

    # Supplement with live ClinicalTrials.gov v2 studies ONLY for genuine target-directed modalities
    import re as _re

    hyphen_sym = _re.sub(r"^([A-Z]{2,})(\d+[A-Z]*)$", r"\1-\2", target.symbol)
    sym_terms = f'"{target.symbol}"' if hyphen_sym == target.symbol else f'("{target.symbol}" OR "{hyphen_sym}")'
    ct_payload, ct_sha = client.get_json(
        "clinicaltrials",
        CLINICALTRIALS_URL,
        params={
            "query.intr": sym_terms,
            "pageSize": 20,
        },
    )
    ct_records: list[ClinicalTrialRegistryRecord] = []
    ct_max_phase = 0
    direct_modality_re = _re.compile(
        rf"\b(?:ANTI[-\s]*(?:{target.symbol}|{hyphen_sym})|(?:{target.symbol}|{hyphen_sym})[-\s]*(?:INHIBITOR|ANTIBODY|AGONIST|ANTAGONIST|MODULATOR|BLOCKER|DEGRADER|GENE\s+THERAPY|ASO|SIRNA))\b",
        _re.IGNORECASE,
    )
    for study in ct_payload.get("studies") or []:
        proto = study.get("protocolSection") or {}
        ident = proto.get("identificationModule") or {}
        status_mod = proto.get("statusModule") or {}
        design_mod = proto.get("designModule") or {}
        nct_id = str(ident.get("nctId") or "")
        title = str(ident.get("briefTitle") or "")
        official = str(ident.get("officialTitle") or "")
        interventions = ((proto.get("armsInterventionsModule") or {}).get("interventions")) or []
        pharm_ivs = [
            iv for iv in interventions
            if str(iv.get("type") or "").upper() in {"DRUG", "BIOLOGICAL", "GENETIC"}
        ]
        if not pharm_ivs:
            continue
        iv_blob = " ".join(f"{iv.get('name', '')} {iv.get('description', '')}" for iv in pharm_ivs)
        check_blob = f"{title} {official} {iv_blob}"
        if any(bad in check_blob.upper() for bad in ("CHIMERIC ANTIGEN", "CAR-T", "CAR.", "CD3/CD28", "AUTOLOGOUS T")):
            continue
        if not direct_modality_re.search(check_blob):
            continue
        phases = [str(p) for p in (design_mod.get("phases") or []) if str(p).upper().startswith("PHASE")]
        overall_status = str(status_mod.get("overallStatus") or "UNKNOWN")
        why_stopped = str(status_mod.get("whyStopped") or "").strip()[:180]
        for ph in phases:
            ct_max_phase = max(ct_max_phase, CT_PHASE_MAP.get(ph.upper(), 0))
        if len(ct_records) < 6:
            ct_records.append(
                ClinicalTrialRegistryRecord(
                    nct_id=nct_id,
                    title=title[:180],
                    phases=phases,
                    overall_status=overall_status,
                    why_stopped=why_stopped,
                )
            )

    # If OpenTargets had zero selective candidates or missed a newer Phase II/III program, incorporate CT.gov max phase (capped at 3 unless approved)
    final_max_phase = max(selective_max_phase, min(ct_max_phase, 3) if selective_max_phase < 4 else 4)

    has_safety_halt = any(
        any(
            cat in {"Safety_Sideeffects", "Negative"}
            or any(tok in st.why_stopped.lower() for tok in ("safety", "toxicity", "adverse", "futility", "ineffective", "risk-benefit"))
            for cat in st.categories + [""]
        )
        for c in candidates
        if not c.is_nonselective_off_target
        for st in c.stopped_trials
    ) or any(
        any(tok in ct.why_stopped.lower() for tok in ("safety", "toxicity", "futility", "lack of efficacy", "adverse"))
        for ct in ct_records
    )

    has_safety_signal = bool(safety_records or warnings_list or has_safety_halt)
    combined_sha = canonical_sha256({"ot": ot_sha, "chembl": chembl_shas, "ct": ct_sha})

    block = OpenTargetsBlock(
        overall_association_score=overall_score,
        genetic_association_score=genetic_score,
        datatype_scores=dt_scores,
        top_associated_diseases=top_diseases,
        tractability=TractabilitySummary(
            small_molecule=sm_ok,
            antibody=ab_ok,
            protac=pr_ok,
            other_modalities=oc_ok,
            active_labels=active_labels[:12],
        ),
        safety_liabilities=safety_records[:10],
        drug_warnings=warnings_list[:10],
        has_safety_signal=has_safety_signal,
        known_drugs_count=known_drugs_count,
        max_clinical_phase=final_max_phase,
        raw_opentargets_max_phase=raw_max_phase,
        clinical_candidates=candidates[:10],
        clinical_trials=ct_records[:6],
        source_sha256=combined_sha,
    )
    return block, tdata
