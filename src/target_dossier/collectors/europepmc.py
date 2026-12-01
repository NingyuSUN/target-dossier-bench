"""Europe PMC / PubMed collector with EvidPort sentence indexing and hazard scanning."""

from __future__ import annotations

import html
import re

from evidport.quoting import sentences as evidport_sentences
from evidport.verification import compute_quote_hazards

from ..models import EvidPortSentence, LiteratureArticle, TargetCohortItem
from .http_cache import CachedHttpClient, sha256_bytes

EPMC_SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
TAG_RE = re.compile(r"<[^>]+>")


def clean_abstract(raw_html: str) -> str:
    unescaped = html.unescape(TAG_RE.sub(" ", raw_html))
    return " ".join(unescaped.split()).strip()


def build_evidport_sentences(abstract_text: str) -> list[EvidPortSentence]:
    collapsed = " ".join(abstract_text.split())
    spans = evidport_sentences(collapsed)
    block = {
        "text": collapsed,
        "kind": "paragraph",
        "location_accuracy": "region",
        "issues": [],
        "superscripts": [],
        "symbol_font_spans": [],
    }
    out: list[EvidPortSentence] = []
    for idx, (start, end) in enumerate(spans, start=1):
        hazards = compute_quote_hazards(block, span=(start, end))
        out.append(
            EvidPortSentence(
                index=idx,
                start=start,
                end=end,
                text=collapsed[start:end],
                hazard_codes=list(hazards["codes"]),
            )
        )
    return out


def collect_literature(
    client: CachedHttpClient,
    target: TargetCohortItem,
    *,
    max_articles: int = 6,
) -> list[LiteratureArticle]:
    queries = [
        *target.pubmed_queries,
        f'TITLE_ABS:("{target.symbol}" AND "{target.primary_disease_name}") AND OPEN_ACCESS:Y AND HAS_ABSTRACT:Y',
        f'TITLE_ABS:("{target.symbol}" AND ("safety" OR "toxicity" OR "adverse" OR "terminated" OR "phase")) AND HAS_ABSTRACT:Y',
    ]

    articles: list[LiteratureArticle] = []
    seen_pmids: set[str] = set()
    # Cap primary queries at 3 papers each so both efficacy/genetics AND safety/failure queries contribute
    per_query_cap = 3

    for q_idx, query in enumerate(queries):
        if len(articles) >= max_articles:
            break
        added_this_query = 0
        q_limit = per_query_cap if q_idx < len(target.pubmed_queries) else max_articles
        payload, _ = client.get_json(
            "europepmc",
            EPMC_SEARCH_URL,
            params={
                "query": query,
                "format": "json",
                "resultType": "core",
                "pageSize": 10,
            },
        )
        results = ((payload.get("resultList") or {}).get("result")) or []
        for item in results:
            if len(articles) >= max_articles or added_this_query >= q_limit:
                break
            pmid = str(item.get("pmid") or "").strip()
            if not pmid or pmid in seen_pmids:
                continue
            pub_type = " ".join(
                (item.get("pubTypeList") or {}).get("pubType") or []
            ).lower()
            if "retracted" in pub_type or "retraction" in pub_type:
                continue
            raw_abs = str(item.get("abstractText") or "").strip()
            cleaned = clean_abstract(raw_abs)
            if len(cleaned) < 160:
                continue
            sent_list = build_evidport_sentences(cleaned)
            if len(sent_list) < 2:
                continue

            seen_pmids.add(pmid)
            added_this_query += 1
            pmcid = str(item.get("pmcid") or "").strip() or None
            doi = str(item.get("doi") or "").strip() or None
            title = clean_abstract(str(item.get("title") or ""))
            journal = str(
                ((item.get("journalInfo") or {}).get("journal") or {}).get("title")
                or item.get("journalTitle")
                or "PubMed"
            )
            try:
                pub_year = int(item.get("pubYear") or 0)
            except ValueError:
                pub_year = 0
            is_oa = str(item.get("isOpenAccess") or "N").upper() == "Y" or bool(pmcid)

            articles.append(
                LiteratureArticle(
                    pmid=pmid,
                    pmcid=pmcid,
                    doi=doi,
                    title=title,
                    journal=journal,
                    pub_year=pub_year,
                    is_open_access=is_oa,
                    abstract_text=cleaned,
                    abstract_sha256=sha256_bytes(cleaned.encode("utf-8")),
                    sentences=sent_list,
                )
            )

    return articles


def fetch_pubmed_by_pmid(client: CachedHttpClient, pmid: str) -> LiteratureArticle | None:
    """Lookup any arbitrary PMID cited by an LLM (e.g., Naked Arm A) against live Europe PMC."""
    clean_id = re.sub(r"[^0-9]", "", str(pmid or ""))
    if not clean_id:
        return None
    payload, _ = client.get_json(
        "europepmc_pmid",
        EPMC_SEARCH_URL,
        params={
            "query": f"EXT_ID:{clean_id} AND SRC:MED",
            "format": "json",
            "resultType": "core",
            "pageSize": 2,
        },
    )
    results = ((payload.get("resultList") or {}).get("result")) or []
    for item in results:
        if str(item.get("pmid") or "").strip() == clean_id:
            raw_abs = str(item.get("abstractText") or "").strip()
            cleaned = clean_abstract(raw_abs)
            sent_list = build_evidport_sentences(cleaned) if cleaned else []
            title = clean_abstract(str(item.get("title") or ""))
            journal = str(
                ((item.get("journalInfo") or {}).get("journal") or {}).get("title")
                or item.get("journalTitle")
                or "PubMed"
            )
            try:
                pub_year = int(item.get("pubYear") or 0)
            except ValueError:
                pub_year = 0
            return LiteratureArticle(
                pmid=clean_id,
                pmcid=str(item.get("pmcid") or "").strip() or None,
                doi=str(item.get("doi") or "").strip() or None,
                title=title,
                journal=journal,
                pub_year=pub_year,
                is_open_access=str(item.get("isOpenAccess") or "N").upper() == "Y",
                abstract_text=cleaned,
                abstract_sha256=sha256_bytes(cleaned.encode("utf-8")),
                sentences=sent_list,
            )
    return None
