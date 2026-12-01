"""gnomAD v4 GraphQL collector with OpenTargets geneticConstraint fallback."""

from __future__ import annotations

from ..models import GnomadConstraintBlock, TargetCohortItem
from .http_cache import CachedHttpClient, canonical_sha256

GNOMAD_API = "https://gnomad.broadinstitute.org/api"

GNOMAD_QUERY = """
query GeneConstraint($geneId: String!) {
  gene(gene_id: $geneId, reference_genome: GRCh38) {
    gene_id
    symbol
    gnomad_constraint {
      pLI
      oe_lof
      oe_lof_upper
      mis_z
    }
  }
}
"""

OT_CONSTRAINT_QUERY = """
query OtConstraint($ensemblId: String!) {
  target(ensemblId: $ensemblId) {
    geneticConstraint {
      constraintType
      score
      oe
      oeUpper
    }
  }
}
"""


def collect_gnomad(
    client: CachedHttpClient,
    target: TargetCohortItem,
) -> GnomadConstraintBlock:
    pli: float | None = None
    loeuf: float | None = None
    mis_z: float | None = None
    oe_lof: float | None = None
    source = "gnomAD_v4"
    shas: dict[str, str] = {}

    try:
        payload, g_sha = client.post_graphql(
            "gnomad",
            GNOMAD_API,
            GNOMAD_QUERY,
            {"geneId": target.ensembl_id},
        )
        shas["gnomad"] = g_sha
        gene_obj = (payload.get("data") or {}).get("gene") or {}
        cons = gene_obj.get("gnomad_constraint") or {}
        if cons:
            pli = round(float(cons["pLI"]), 4) if cons.get("pLI") is not None else None
            loeuf = round(float(cons["oe_lof_upper"]), 4) if cons.get("oe_lof_upper") is not None else None
            oe_lof = round(float(cons["oe_lof"]), 4) if cons.get("oe_lof") is not None else None
            mis_z = round(float(cons["mis_z"]), 4) if cons.get("mis_z") is not None else None
    except Exception:  # noqa: BLE001
        pass

    if loeuf is None and pli is None:
        ot_payload, ot_sha = client.post_graphql(
            "opentargets_constraint",
            "https://api.platform.opentargets.org/api/v4/graphql",
            OT_CONSTRAINT_QUERY,
            {"ensemblId": target.ensembl_id},
        )
        shas["ot_constraint"] = ot_sha
        source = "OpenTargets_gnomAD"
        for row in ((ot_payload.get("data") or {}).get("target") or {}).get("geneticConstraint") or []:
            ctype = str(row.get("constraintType") or "").lower()
            if ctype == "lof":
                pli = round(float(row["score"]), 4) if row.get("score") is not None else pli
                oe_lof = round(float(row["oe"]), 4) if row.get("oe") is not None else oe_lof
                loeuf = round(float(row["oeUpper"]), 4) if row.get("oeUpper") is not None else loeuf
            elif ctype == "mis":
                mis_z = round(float(row["score"]), 4) if row.get("score") is not None else mis_z

    high_intolerance = bool((loeuf is not None and loeuf < 0.35) or (pli is not None and pli >= 0.9))
    return GnomadConstraintBlock(
        pli=pli,
        loeuf=loeuf,
        missense_z=mis_z,
        oe_lof=oe_lof,
        constraint_source=source,
        high_lof_intolerance=high_intolerance,
        source_sha256=canonical_sha256(shas),
    )
