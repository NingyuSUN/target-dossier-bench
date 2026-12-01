"""Human Protein Atlas (HPA) + GTEx / PRIDE vital-organ expression collector."""

from __future__ import annotations

from ..models import TargetCohortItem, TissueExpressionBlock
from .http_cache import CachedHttpClient, canonical_sha256

HPA_JSON_URL = "https://www.proteinatlas.org/{ensembl_id}.json"
OPENTARGETS_GQL = "https://api.platform.opentargets.org/api/v4/graphql"

EXPRESSION_QUERY = """
query VitalExpression($ensemblId: String!) {
  target(ensemblId: $ensemblId) {
    baselineExpression(page: { index: 0, size: 2000 }) {
      rows {
        datasourceId
        datatypeId
        unit
        median
        tissueBiosampleFromSource
      }
    }
  }
}
"""

VITAL_ORGAN_PATTERNS: dict[str, tuple[str, ...]] = {
    "heart": ("heart - left ventricle", "heart - atrial appendage", "heart muscle", "heart"),
    "brain": ("brain - cortex", "brain - frontal cortex", "cerebral cortex", "brain"),
    "liver": ("liver",),
    "bone_marrow_blood": ("whole blood", "bone marrow", "spleen"),
    "small_intestine": ("small intestine", "colon - transverse", "duodenum"),
    "lung": ("lung",),
    "kidney": ("kidney - cortex", "kidney - medulla", "kidney"),
}


def collect_hpa_expression(
    client: CachedHttpClient,
    target: TargetCohortItem,
) -> TissueExpressionBlock:
    hpa_data, hpa_sha = client.get_json("hpa", HPA_JSON_URL.format(ensembl_id=target.ensembl_id))
    ot_exp, ot_sha = client.post_graphql(
        "opentargets_expression",
        OPENTARGETS_GQL,
        EXPRESSION_QUERY,
        {"ensemblId": target.ensembl_id},
    )

    rna_spec = str(hpa_data.get("RNA tissue specificity") or "Unknown")
    rna_dist = str(hpa_data.get("RNA tissue distribution") or "Unknown")
    protein_classes = [str(x) for x in (hpa_data.get("Protein class") or [])][:8]
    subcell = [str(x) for x in (hpa_data.get("Subcellular location") or [])][:6]

    vital_tpm: dict[str, float] = {}
    vital_prot: dict[str, float] = {}

    # Seed from HPA specific nTPM if available
    hpa_ntpm = hpa_data.get("RNA tissue specific nTPM")
    if isinstance(hpa_ntpm, dict):
        for tissue_name, val in hpa_ntpm.items():
            t_low = tissue_name.lower()
            try:
                fval = float(val)
            except (TypeError, ValueError):
                continue
            for organ, pats in VITAL_ORGAN_PATTERNS.items():
                if any(p in t_low for p in pats):
                    vital_tpm[organ] = round(max(vital_tpm.get(organ, 0.0), fval), 2)

    rows = (((ot_exp.get("data") or {}).get("target") or {}).get("baselineExpression") or {}).get("rows") or []
    for row in rows:
        ds = str(row.get("datasourceId") or "")
        tissue = str(row.get("tissueBiosampleFromSource") or "").lower()
        med = row.get("median")
        if med is None:
            continue
        val = float(med)
        if ds == "gtex":
            for organ, pats in VITAL_ORGAN_PATTERNS.items():
                if any(p in tissue for p in pats):
                    vital_tpm[organ] = round(max(vital_tpm.get(organ, 0.0), val), 2)
        elif ds == "PRIDE":
            for organ, pats in VITAL_ORGAN_PATTERNS.items():
                if any(p in tissue for p in pats):
                    vital_prot[organ] = round(max(vital_prot.get(organ, 0.0), val), 2)

    red_flags: list[str] = []
    for organ in ("heart", "brain", "liver", "bone_marrow_blood", "small_intestine", "lung", "kidney"):
        tpm = vital_tpm.get(organ, 0.0)
        if tpm >= 25.0:
            red_flags.append(f"high_{organ}_rna_tpm:{tpm}")
    if rna_dist.lower() in {"detected in all", "detected in many"} and rna_spec.lower() == "low tissue specificity":
        red_flags.append("ubiquitous_housekeeping_expression")

    return TissueExpressionBlock(
        rna_tissue_specificity=rna_spec,
        rna_tissue_distribution=rna_dist,
        protein_classes=protein_classes,
        subcellular_locations=subcell,
        vital_organ_tpm=vital_tpm,
        vital_organ_proteomics=vital_prot,
        vital_organ_red_flags=red_flags,
        source_sha256=canonical_sha256({"hpa": hpa_sha, "ot_exp": ot_sha}),
    )
