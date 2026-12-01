"""UniProt function + Reactome pathways + STRING interaction partners collector."""

from __future__ import annotations

from ..models import InteractorItem, MechanismBlock, PathwayItem, TargetCohortItem
from .http_cache import CachedHttpClient, canonical_sha256

UNIPROT_URL = "https://rest.uniprot.org/uniprotkb/{accession}.json"
STRING_URL = "https://string-db.org/api/json/interaction_partners"
OPENTARGETS_GQL = "https://api.platform.opentargets.org/api/v4/graphql"

PATHWAY_QUERY = """
query TargetPathways($ensemblId: String!) {
  target(ensemblId: $ensemblId) {
    functionDescriptions
    pathways {
      pathwayId
      pathway
      topLevelTerm
    }
  }
}
"""


def collect_mechanism(
    client: CachedHttpClient,
    target: TargetCohortItem,
) -> MechanismBlock:
    uni_data, uni_sha = client.get_json("uniprot", UNIPROT_URL.format(accession=target.uniprot_id))
    ot_pw, ot_sha = client.post_graphql(
        "opentargets_pathways",
        OPENTARGETS_GQL,
        PATHWAY_QUERY,
        {"ensemblId": target.ensembl_id},
    )
    string_data, str_sha = client.get_json(
        "string",
        STRING_URL,
        params={"identifiers": target.symbol, "species": 9606, "limit": 8},
    )

    func_summary = ""
    for comment in uni_data.get("comments") or []:
        if comment.get("commentType") == "FUNCTION":
            texts = comment.get("texts") or []
            if texts and texts[0].get("value"):
                func_summary = str(texts[0]["value"]).strip()
                break
    if not func_summary:
        ot_funcs = (((ot_pw.get("data") or {}).get("target") or {}).get("functionDescriptions")) or []
        if ot_funcs:
            func_summary = str(ot_funcs[0]).strip()
    func_summary = " ".join(func_summary.split())[:650]

    pathways: list[PathwayItem] = []
    seen_pw: set[str] = set()
    for pw in (((ot_pw.get("data") or {}).get("target") or {}).get("pathways")) or []:
        pid = str(pw.get("pathwayId") or "").strip()
        pname = str(pw.get("pathway") or "").strip()
        if pid and pname and pid not in seen_pw:
            seen_pw.add(pid)
            pathways.append(
                PathwayItem(
                    pathway_id=pid,
                    name=pname,
                    top_level=str(pw.get("topLevelTerm") or ""),
                )
            )
        if len(pathways) >= 8:
            break

    interactors: list[InteractorItem] = []
    seen_partners: set[str] = set()
    if isinstance(string_data, list):
        for row in string_data:
            p_a = str(row.get("preferredName_A") or "")
            p_b = str(row.get("preferredName_B") or "")
            partner = p_b if p_a.upper() == target.symbol.upper() else p_a
            if partner and partner.upper() != target.symbol.upper() and partner not in seen_partners:
                seen_partners.add(partner)
                interactors.append(
                    InteractorItem(
                        partner_symbol=partner,
                        score=round(float(row.get("score") or 0.0), 3),
                    )
                )
            if len(interactors) >= 6:
                break

    return MechanismBlock(
        function_summary=func_summary,
        reactome_pathways=pathways,
        string_interactors=interactors,
        source_sha256=canonical_sha256({"uniprot": uni_sha, "ot_pw": ot_sha, "string": str_sha}),
    )
