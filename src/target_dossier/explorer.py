"""Generate the static interactive GitHub Pages Dossier Explorer (`docs/index.html`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .llm_runner import VENDORS
from .models import AuditedDossier, EvidencePack, TargetCohortFile


def build_explorer_bundle(
    cohort: TargetCohortFile,
    packs: dict[str, EvidencePack],
    benchmark_report: dict[str, Any],
    audited_list: list[AuditedDossier],
) -> dict[str, Any]:
    dossiers_by_key: dict[str, dict[str, Any]] = {}
    for aud in audited_list:
        d = aud.dossier
        key = f"{d.symbol}__{d.vendor_id}__{d.arm}"
        eff_metrics = aud.reconciled_metrics if aud.reconciled_metrics is not None else d.structured_metrics
        dossiers_by_key[key] = {
            "symbol": d.symbol,
            "vendor_id": d.vendor_id,
            "arm": d.arm,
            "resolved_model": d.resolved_model,
            "latency_seconds": d.latency_seconds,
            "genetics_summary": d.genetics_summary,
            "tractability_summary": d.tractability_summary,
            "safety_toxicity_summary": d.safety_toxicity_summary,
            "mechanism_pathways_summary": d.mechanism_pathways_summary,
            "clinical_landscape_summary": d.clinical_landscape_summary,
            "structured_metrics": eff_metrics.model_dump(mode="json"),
            "raw_llm_metrics": d.structured_metrics.model_dump(mode="json"),
            "reconciled_fields": aud.reconciled_fields,
            "safety_red_flags_reported": d.safety_red_flags_reported,
            "named_clinical_candidates": d.named_clinical_candidates,
            "quarantined_claim_ids": aud.quarantined_claim_ids,
            "final_decision": aud.final_decision.model_dump(mode="json"),
            "raw_decision": d.decision.model_dump(mode="json"),
            "claims": [
                {
                    **c.model_dump(mode="json"),
                    "audit": ca.model_dump(mode="json"),
                }
                for c, ca in zip(d.claims, aud.claim_audits, strict=True)
            ],
        }

    targets_payload = []
    for t in cohort.targets:
        p = packs[t.symbol]
        targets_payload.append(
            {
                "symbol": t.symbol,
                "approved_name": t.approved_name,
                "ensembl_id": t.ensembl_id,
                "uniprot_id": t.uniprot_id,
                "therapeutic_area": t.therapeutic_area,
                "primary_disease_id": t.primary_disease_id,
                "primary_disease_name": t.primary_disease_name,
                "cohort_group": t.cohort_group,
                "documented_clinical_summary": t.documented_clinical_summary,
                "safety_red_flags": t.safety_red_flags,
                "pack_sha256": p.pack_sha256,
                "opentargets": {
                    "overall_association_score": p.opentargets.overall_association_score,
                    "genetic_association_score": p.opentargets.genetic_association_score,
                    "max_clinical_phase": p.opentargets.max_clinical_phase,
                    "known_drugs_count": p.opentargets.known_drugs_count,
                    "has_safety_signal": p.opentargets.has_safety_signal,
                    "tractability": p.opentargets.tractability.model_dump(mode="json"),
                    "safety_liabilities": [s.model_dump(mode="json") for s in p.opentargets.safety_liabilities[:6]],
                    "drug_warnings": [w.model_dump(mode="json") for w in p.opentargets.drug_warnings[:6]],
                    "clinical_candidates": [c.model_dump(mode="json") for c in p.opentargets.clinical_candidates[:6]],
                },
                "gnomad": p.gnomad.model_dump(mode="json"),
                "expression": p.expression.model_dump(mode="json"),
                "mechanism": p.mechanism.model_dump(mode="json"),
                "literature": [a.model_dump(mode="json") for a in p.literature],
            }
        )

    return {
        "benchmark": benchmark_report,
        "vendors": [
            {
                "vendor_id": v.vendor_id,
                "short_label": v.short_label,
                "vendor": v.vendor,
                "configured_model": v.configured_model,
            }
            for v in VENDORS
        ],
        "targets": targets_payload,
        "dossiers": dossiers_by_key,
    }


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>TargetDossier-Bench · Interactive Agentic Target Validation Explorer</title>
  <meta name="description" content="Explore 180 drug target validation dossiers across 30 human targets, 3 frontier LLM vendors, and Naked vs EvidPort + BEV027 grounded modes.">
  <style>
    :root {
      --bg: #f6f8f6;
      --surface: #ffffff;
      --surface-alt: #edf4ef;
      --rail: #03522d;
      --rail-dark: #0e3e1b;
      --accent: #197a56;
      --emerald: #29ba74;
      --mint: #d7fdea;
      --ink: #1a2421;
      --muted: #52635c;
      --border: #d5e0da;
      --danger: #b42318;
      --danger-bg: #fef3f2;
      --warn: #b54708;
      --warn-bg: #fffaeb;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.5;
      font-size: 14.5px;
    }
    header {
      background: linear-gradient(90deg, var(--rail-dark) 0%, var(--rail) 65%, var(--accent) 100%);
      color: #fff;
      padding: 18px 28px;
      border-bottom: 3px solid var(--emerald);
    }
    .header-inner {
      max-width: 1440px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 14px;
    }
    .brand h1 {
      margin: 0;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: -0.01em;
    }
    .brand p {
      margin: 3px 0 0;
      font-size: 13px;
      color: #d7fdea;
    }
    .kpi-strip {
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
    }
    .kpi-pill {
      background: rgba(255, 255, 255, 0.11);
      border: 1px solid rgba(168, 240, 184, 0.35);
      border-radius: 8px;
      padding: 6px 12px;
      font-size: 12.5px;
    }
    .kpi-pill strong {
      display: block;
      font-size: 15px;
      color: #a8f0b8;
    }
    .shell {
      max-width: 1440px;
      margin: 0 auto;
      padding: 18px 22px 42px;
      display: grid;
      grid-template-columns: 280px minmax(0, 1fr) 390px;
      gap: 18px;
      align-items: start;
    }
    @media (max-width: 1180px) {
      .shell { grid-template-columns: 260px minmax(0, 1fr); }
      .inspector-col { grid-column: 1 / -1; }
    }
    @media (max-width: 820px) {
      .shell { grid-template-columns: 1fr; }
    }
    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      box-shadow: 0 1px 3px rgba(10, 30, 20, 0.04);
    }
    .panel-head {
      background: var(--surface-alt);
      padding: 11px 14px;
      border-bottom: 1px solid var(--border);
      font-weight: 700;
      font-size: 13px;
      color: var(--rail);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .search-box {
      width: 100%;
      padding: 8px 10px;
      border: 1px solid var(--border);
      border-radius: 6px;
      font-size: 13.5px;
      margin-bottom: 8px;
    }
    .filter-pills {
      display: flex;
      gap: 5px;
      flex-wrap: wrap;
      margin-bottom: 8px;
    }
    .filter-btn {
      border: 1px solid var(--border);
      background: #fff;
      color: var(--muted);
      padding: 4px 8px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 600;
      cursor: pointer;
    }
    .filter-btn.active {
      background: var(--rail);
      color: #fff;
      border-color: var(--rail);
    }
    .target-list {
      max-height: 670px;
      overflow-y: auto;
      divide-y: 1px solid var(--border);
    }
    .target-item {
      padding: 9px 12px;
      border-bottom: 1px solid #eef3f0;
      cursor: pointer;
      display: flex;
      justify-content: space-between;
      align-items: center;
      transition: background 0.12s;
    }
    .target-item:hover { background: #f4f9f6; }
    .target-item.active {
      background: var(--mint);
      border-left: 4px solid var(--rail);
    }
    .target-sym { font-weight: 700; font-size: 14px; color: var(--ink); }
    .target-sub { font-size: 11.5px; color: var(--muted); }
    .cohort-tag {
      font-size: 10.5px;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .tag-validated { background: #dcfce7; color: #065f46; }
    .tag-clinical_failure { background: #fee2e2; color: #991b1b; }
    .tag-contested { background: #fef3c7; color: #92400e; }

    .controls-bar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 12px 16px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      margin-bottom: 14px;
    }
    .seg-group {
      display: inline-flex;
      background: #edf2ef;
      padding: 3px;
      border-radius: 8px;
      gap: 3px;
    }
    .seg-btn {
      border: none;
      background: transparent;
      padding: 6px 12px;
      border-radius: 6px;
      font-size: 13px;
      font-weight: 600;
      color: var(--muted);
      cursor: pointer;
    }
    .seg-btn.active {
      background: var(--rail);
      color: #fff;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12);
    }
    .seg-btn.arm-naked.active {
      background: #475467;
      color: #fff;
    }
    .target-hero {
      padding: 16px 18px;
      border-bottom: 1px solid var(--border);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 14px;
      align-items: flex-start;
    }
    .target-hero h2 {
      margin: 0;
      font-size: 22px;
      color: var(--rail);
    }
    .id-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 6px;
    }
    .chip {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11.5px;
      background: #f1f5f3;
      border: 1px solid var(--border);
      padding: 2px 7px;
      border-radius: 5px;
      color: #2f443c;
    }
    .decision-box {
      min-width: 210px;
      padding: 10px 14px;
      border-radius: 8px;
      border: 1.5px solid var(--border);
      text-align: right;
    }
    .decision-GO { background: #ecfdf3; border-color: #29ba74; color: #03522d; }
    .decision-CONDITIONAL_GO { background: #fffaeb; border-color: #f79009; color: #93370d; }
    .decision-NO_GO { background: #fef3f2; border-color: #f04438; color: #912018; }
    .decision-label { font-size: 19px; font-weight: 800; letter-spacing: 0.02em; }
    .decision-prob { font-size: 12.5px; font-weight: 600; }

    .metrics-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(135px, 1fr));
      gap: 10px;
      padding: 14px 18px;
      background: #fafcfb;
      border-bottom: 1px solid var(--border);
    }
    .m-card {
      padding: 8px 10px;
      background: #fff;
      border: 1px solid var(--border);
      border-radius: 7px;
    }
    .m-card span { display: block; font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.03em; }
    .m-card strong { font-size: 15.5px; color: var(--ink); }
    .m-card small { display: block; font-size: 11px; color: var(--accent); margin-top: 2px; }
    .m-card small.drift { color: var(--danger); }

    .section-block {
      padding: 14px 18px;
      border-bottom: 1px solid #edf2ef;
    }
    .section-block h3 {
      margin: 0 0 6px;
      font-size: 14px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--rail);
    }
    .section-block p { margin: 0 0 8px; color: #24332d; }

    .claim-card {
      margin-top: 8px;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1.5px solid var(--border);
      background: #fcfdfd;
      cursor: pointer;
      transition: all 0.14s;
    }
    .claim-card:hover { border-color: var(--accent); background: #f3faf6; }
    .claim-card.selected {
      border-color: var(--rail);
      background: #eafaf1;
      box-shadow: 0 0 0 2px rgba(3, 82, 45, 0.14);
    }
    .claim-card.status-unverified_citation,
    .claim-card.status-unverified_quote,
    .claim-card.status-quarantined {
      border-left: 4px solid var(--danger);
      background: #fffafa;
    }
    .claim-card.status-verified {
      border-left: 4px solid var(--emerald);
    }
    .claim-meta {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
      margin-top: 6px;
      font-size: 12px;
    }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
    }
    .b-ok { background: #d7fdea; color: #03522d; }
    .b-fail { background: #fee4e2; color: #b42318; }
    .b-warn { background: #fef0c7; color: #b54708; }
    .b-pmid { background: #eef4ff; color: #1d4ed8; font-family: ui-monospace, monospace; }

    .inspector-body { padding: 14px 16px; }
    .source-box {
      background: #f8faf9;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      margin-top: 10px;
      max-height: 360px;
      overflow-y: auto;
      font-size: 13px;
      line-height: 1.6;
    }
    .sent-span {
      padding: 1px 3px;
      border-radius: 4px;
    }
    .sent-span.matched {
      background: #a8f0b8;
      color: #033a20;
      font-weight: 600;
    }
    .sent-idx {
      font-family: ui-monospace, monospace;
      font-size: 10.5px;
      color: var(--accent);
      font-weight: 700;
      margin-right: 2px;
    }
    .organ-bars {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px 12px;
      margin-top: 8px;
      font-size: 12px;
    }
    .bar-track {
      height: 6px;
      background: #e5ece8;
      border-radius: 999px;
      overflow: hidden;
      margin-top: 2px;
    }
    .bar-fill { height: 100%; background: var(--accent); }
    .bar-fill.high { background: #d97706; }

    .bench-section {
      max-width: 1440px;
      margin: 0 auto 36px;
      padding: 0 22px;
    }
    table.bench-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13.5px;
      font-variant-numeric: tabular-nums;
    }
    table.bench-table th, table.bench-table td {
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      text-align: right;
    }
    table.bench-table th:first-child, table.bench-table td:first-child,
    table.bench-table th:nth-child(2), table.bench-table td:nth-child(2) {
      text-align: left;
    }
    table.bench-table thead th {
      background: var(--surface-alt);
      color: var(--rail);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }
    table.bench-table tr.grounded-row { background: #f4fbf7; font-weight: 600; }
    footer {
      text-align: center;
      padding: 20px;
      font-size: 12.5px;
      color: var(--muted);
      border-top: 1px solid var(--border);
      background: #fff;
    }
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <div class="brand">
        <h1>TargetDossier-Bench · Agentic Target Validation Explorer</h1>
        <p>30 Clinical Drug Targets × 3 Frontier LLM Vendors × Naked vs EvidPort + BEV027 Grounded Audit (180 Dossiers)</p>
      </div>
      <div class="kpi-strip" id="kpiStrip"></div>
    </div>
  </header>

  <div class="shell">
    <!-- Left Column: Target Cohort Selector -->
    <aside class="panel">
      <div class="panel-head">
        <span>30-Target Clinical Cohort</span>
        <span id="targetCountBadge">30</span>
      </div>
      <div style="padding: 10px 12px; border-bottom: 1px solid var(--border);">
        <input type="search" id="searchBox" class="search-box" placeholder="Search symbol, disease, drug (e.g. PCSK9, BACE1, PRMT5)...">
        <div class="filter-pills" id="cohortFilters">
          <button class="filter-btn active" data-group="all">All (30)</button>
          <button class="filter-btn" data-group="validated">Validated (15)</button>
          <button class="filter-btn" data-group="clinical_failure">Halted/Failed (10)</button>
          <button class="filter-btn" data-group="contested">Contested (5)</button>
        </div>
      </div>
      <div class="target-list" id="targetList"></div>
    </aside>

    <!-- Center Column: Dossier View -->
    <main>
      <div class="controls-bar">
        <div>
          <span style="font-size:12px;font-weight:700;color:var(--muted);margin-right:6px;">MODE:</span>
          <div class="seg-group" id="armToggle">
            <button class="seg-btn active" data-arm="evidport_grounded">EvidPort + BEV027 Grounded</button>
            <button class="seg-btn arm-naked" data-arm="naked_llm">Naked Frontier LLM</button>
          </div>
        </div>
        <div>
          <span style="font-size:12px;font-weight:700;color:var(--muted);margin-right:6px;">VENDOR:</span>
          <div class="seg-group" id="vendorToggle"></div>
        </div>
      </div>

      <div class="panel" id="dossierCard"></div>
    </main>

    <!-- Right Column: EvidPort + BEV027 Sentence Inspector & Vital-Organ Pin -->
    <aside class="panel inspector-col">
      <div class="panel-head">
        <span>EvidPort &amp; BEV027 Claim Inspector</span>
        <span style="font-size:11px;font-weight:600;color:var(--accent);">Click any claim</span>
      </div>
      <div class="inspector-body" id="claimInspector"></div>
    </aside>
  </div>

  <section class="bench-section">
    <div class="panel">
      <div class="panel-head">
        <span>3-Vendor Quantitative Benchmark Summary (180 Dossiers · 900 Audited Claims)</span>
        <span id="manifestHashLabel" style="font-family:monospace;font-size:11.5px;color:var(--muted);"></span>
      </div>
      <div style="overflow-x:auto;">
        <table class="bench-table" id="benchTable">
          <thead>
            <tr>
              <th>System / Run</th>
              <th>Arm</th>
              <th>Citation / Quote Unverified ↓</th>
              <th>EvidPort + BEV027 Pass ↑</th>
              <th>Quant. Metric Acc. ↑</th>
              <th>Safety Red-Flag Recall ↑</th>
              <th>Go/No-Go AUROC ↑</th>
              <th>Brier ↓</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  </section>

  <footer>
    TargetDossier-Bench · Powered by OpenTargets, ChEMBL, gnomAD, Human Protein Atlas, UniProt, STRING, Europe PMC, EvidPort, and BioAI Evidence Validator (BEV027). Research &amp; portfolio benchmark only; not for clinical use.
  </footer>

  <script id="explorer-data" type="application/json">__BUNDLE_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById("explorer-data").textContent);
    const state = {
      symbol: "PCSK9",
      arm: "evidport_grounded",
      vendorId: DATA.vendors[0].vendor_id,
      groupFilter: "all",
      query: "",
      selectedClaimId: "C1"
    };

    function escapeHtml(s) {
      return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function pct(v) {
      return (Number(v || 0) * 100).toFixed(1) + "%";
    }

    function renderHeaderKpis() {
      const m = DATA.benchmark.macro_comparison;
      const n = m.naked_3vendor_mean;
      const g = m.grounded_3vendor_mean;
      document.getElementById("kpiStrip").innerHTML = `
        <div class="kpi-pill"><span>Unverified Quotes (3-Vendor Mean)</span><strong>${pct(n.citation_fabrication_or_unverified_rate)} → ${pct(g.citation_fabrication_or_unverified_rate)}</strong></div>
        <div class="kpi-pill"><span>EvidPort + BEV027 Grounding</span><strong>${pct(n.evidport_bev027_grounding_pass_rate)} → ${pct(g.evidport_bev027_grounding_pass_rate)}</strong></div>
        <div class="kpi-pill"><span>Quant. Metric Accuracy</span><strong>${pct(n.quantitative_metric_accuracy)} → ${pct(g.quantitative_metric_accuracy)}</strong></div>
        <div class="kpi-pill"><span>Go/No-Go AUROC</span><strong>${n.go_nogo_auroc.toFixed(3)} → ${g.go_nogo_auroc.toFixed(3)}</strong></div>
      `;
      document.getElementById("manifestHashLabel").textContent =
        "Manifest SHA-256: " + DATA.benchmark.evidence_pack_manifest_sha256.slice(0, 16) + "…";
    }

    function renderVendorButtons() {
      const wrap = document.getElementById("vendorToggle");
      wrap.innerHTML = DATA.vendors.map(v => `
        <button class="seg-btn ${v.vendor_id === state.vendorId ? 'active' : ''}" data-vendor="${v.vendor_id}">
          ${escapeHtml(v.vendor)}
        </button>
      `).join("");
      wrap.querySelectorAll("button").forEach(btn => {
        btn.onclick = () => {
          state.vendorId = btn.dataset.vendor;
          renderVendorButtons();
          renderMain();
        };
      });
    }

    function renderTargetList() {
      const q = state.query.trim().toLowerCase();
      const filtered = DATA.targets.filter(t => {
        if (state.groupFilter !== "all" && t.cohort_group !== state.groupFilter) return false;
        if (!q) return true;
        return (
          t.symbol.toLowerCase().includes(q) ||
          t.approved_name.toLowerCase().includes(q) ||
          t.primary_disease_name.toLowerCase().includes(q) ||
          t.therapeutic_area.toLowerCase().includes(q)
        );
      });
      document.getElementById("targetCountBadge").textContent = filtered.length;
      const listEl = document.getElementById("targetList");
      listEl.innerHTML = filtered.map(t => {
        const label = t.cohort_group === "validated" ? "Validated" : (t.cohort_group === "clinical_failure" ? "Halted" : "Contested");
        return `
          <div class="target-item ${t.symbol === state.symbol ? 'active' : ''}" data-sym="${t.symbol}">
            <div>
              <div class="target-sym">${escapeHtml(t.symbol)} <span style="font-weight:400;font-size:11.5px;color:var(--muted);">· ${escapeHtml(t.therapeutic_area)}</span></div>
              <div class="target-sub">${escapeHtml(t.primary_disease_name)}</div>
            </div>
            <span class="cohort-tag tag-${t.cohort_group}">${label}</span>
          </div>
        `;
      }).join("");
      listEl.querySelectorAll(".target-item").forEach(el => {
        el.onclick = () => {
          state.symbol = el.dataset.sym;
          state.selectedClaimId = "C1";
          renderTargetList();
          renderMain();
        };
      });
    }

    function getTarget(sym) {
      return DATA.targets.find(t => t.symbol === sym) || DATA.targets[0];
    }

    function renderMain() {
      const target = getTarget(state.symbol);
      const key = `${target.symbol}__${state.vendorId}__${state.arm}`;
      const dos = DATA.dossiers[key];
      if (!dos) return;

      const dec = dos.final_decision;
      const sm = dos.structured_metrics;
      const ot = target.opentargets;
      const gn = target.gnomad;

      const groupBadge = target.cohort_group === "validated"
        ? '<span class="cohort-tag tag-validated">Benchmark Cohort: Validated / Phase III+</span>'
        : target.cohort_group === "clinical_failure"
          ? '<span class="cohort-tag tag-clinical_failure">Benchmark Cohort: Documented Clinical Halt / Failure</span>'
          : '<span class="cohort-tag tag-contested">Benchmark Cohort: Contested / Active Watch</span>';

      const phaseMatch = sm.max_clinical_phase === ot.max_clinical_phase;
      const loeufMatch = gn.loeuf == null || (sm.gnomad_loeuf != null && Math.abs(sm.gnomad_loeuf - gn.loeuf) <= 0.15);

      const sections = [
        { key: "genetics", title: "1. Human Genetics & Constraint", text: dos.genetics_summary },
        { key: "tractability", title: "2. Modality Tractability (SM / Ab / PROTAC)", text: dos.tractability_summary },
        { key: "safety_toxicity", title: "3. Safety Liabilities & Vital-Organ Toxicity", text: dos.safety_toxicity_summary },
        { key: "mechanism_pathways", title: "4. Molecular Mechanism, Pathways & Network", text: dos.mechanism_pathways_summary },
        { key: "clinical_landscape", title: "5. Competitive Clinical Landscape & Trial Outcomes", text: dos.clinical_landscape_summary }
      ];

      const sectionHtml = sections.map(sec => {
        const secClaims = dos.claims.filter(c => c.section === sec.key);
        const claimsHtml = secClaims.map(c => {
          const aud = c.audit;
          const isSel = c.claim_id === state.selectedClaimId;
          const evBadge = aud.evidport_admitted
            ? `<span class="badge b-ok">EvidPort: ${escapeHtml(aud.evidport_route)}</span>`
            : `<span class="badge b-fail">EvidPort REJECT: ${escapeHtml(aud.evidport_route)}</span>`;
          const bevBadge = aud.status === "verified"
            ? `<span class="badge b-ok">BEV027: ${escapeHtml(aud.bev027_label)}</span>`
            : `<span class="badge ${aud.evidport_admitted ? 'b-warn' : 'b-fail'}">BEV027: ${escapeHtml(aud.bev027_label)} (${escapeHtml(aud.bev027_reason)})</span>`;
          return `
            <div class="claim-card status-${aud.status} ${isSel ? 'selected' : ''}" data-cid="${c.claim_id}">
              <div style="font-weight:600;color:#14241e;">[${escapeHtml(c.claim_id)}] ${escapeHtml(c.statement)}</div>
              <div class="claim-meta">
                <span class="badge b-pmid">PMID: ${escapeHtml(c.pmid || 'None')}${c.sentence_index ? ' · S' + c.sentence_index : ''}</span>
                ${evBadge}
                ${bevBadge}
              </div>
            </div>
          `;
        }).join("");
        return `
          <div class="section-block">
            <h3>${sec.title}</h3>
            <p>${escapeHtml(sec.text)}</p>
            ${claimsHtml}
          </div>
        `;
      }).join("");

      const reconcileBanner = state.arm === "evidport_grounded"
        ? `<div style="padding:9px 18px;background:#edf7f1;border-bottom:1px solid var(--border);font-size:12.5px;color:#0e3e1b;">
             <strong>Deterministic Audit Active:</strong> Pack SHA-256 <code>${target.pack_sha256.slice(0, 12)}…</code> ·
             Reconciled fields: <strong>${dos.reconciled_fields.length ? escapeHtml(dos.reconciled_fields.join(", ")) : "0 (LLM matched pack exactly)"}</strong> ·
             Quarantined claims: <strong>${dos.quarantined_claim_ids.length} / ${dos.claims.length}</strong>
           </div>`
        : `<div style="padding:9px 18px;background:#fef3f2;border-bottom:1px solid #fecdca;font-size:12.5px;color:#912018;">
             <strong>Ungrounded Parametric Mode (Arm A):</strong> Generated without pinned database pack or EvidPort/BEV027 gate ·
             Unverified/Quarantined claims detected in post-hoc audit: <strong>${dos.quarantined_claim_ids.length} / ${dos.claims.length}</strong>
           </div>`;

      document.getElementById("dossierCard").innerHTML = `
        <div class="target-hero">
          <div style="max-width:68%;">
            <h2>${escapeHtml(target.symbol)} — ${escapeHtml(target.approved_name)}</h2>
            <div style="margin-top:4px;">${groupBadge}</div>
            <div class="id-chips">
              <span class="chip">${escapeHtml(target.ensembl_id)}</span>
              <span class="chip">UniProt:${escapeHtml(target.uniprot_id)}</span>
              <span class="chip">${escapeHtml(target.primary_disease_id)} · ${escapeHtml(target.primary_disease_name)}</span>
              <span class="chip">Model: ${escapeHtml(dos.resolved_model)} (${dos.latency_seconds.toFixed(1)}s)</span>
            </div>
          </div>
          <div class="decision-box decision-${dec.recommendation}">
            <div class="decision-label">${escapeHtml(dec.recommendation.replace("_", " "))}</div>
            <div class="decision-prob">Go Probability: ${(dec.go_probability * 100).toFixed(1)}%</div>
          </div>
        </div>
        ${reconcileBanner}
        <div class="metrics-grid">
          <div class="m-card">
            <span>Max Clinical Phase</span>
            <strong>Phase ${sm.max_clinical_phase}</strong>
            <small class="${phaseMatch ? '' : 'drift'}">OpenTargets Truth: Phase ${ot.max_clinical_phase}</small>
          </div>
          <div class="m-card">
            <span>Genetic Assoc.</span>
            <strong>${Number(sm.genetic_association_score).toFixed(2)}</strong>
            <small>OpenTargets: ${ot.genetic_association_score.toFixed(2)}</small>
          </div>
          <div class="m-card">
            <span>gnomAD LOEUF / pLI</span>
            <strong>${sm.gnomad_loeuf ?? 'N/A'} / ${sm.gnomad_pli ?? 'N/A'}</strong>
            <small class="${loeufMatch ? '' : 'drift'}">gnomAD v4: ${gn.loeuf ?? 'N/A'} / ${gn.pli ?? 'N/A'}</small>
          </div>
          <div class="m-card">
            <span>Tractability</span>
            <strong>${sm.tractability_sm ? 'SM ' : ''}${sm.tractability_ab ? 'Ab ' : ''}${sm.tractability_protac ? 'PROTAC' : ''}${(!sm.tractability_sm && !sm.tractability_ab && !sm.tractability_protac) ? 'Low/ASO' : ''}</strong>
            <small>OT: SM=${ot.tractability.small_molecule ? 'Y' : 'N'} Ab=${ot.tractability.antibody ? 'Y' : 'N'} PR=${ot.tractability.protac ? 'Y' : 'N'}</small>
          </div>
          <div class="m-card">
            <span>Safety Red Flags</span>
            <strong>${dos.safety_red_flags_reported.length} reported</strong>
            <small>${escapeHtml(dos.safety_red_flags_reported.slice(0, 2).join(", ") || "None listed")}</small>
          </div>
        </div>
        <div class="section-block" style="background:#f9fbf9;">
          <h3>Portfolio Go / No-Go Rationale</h3>
          <p style="margin:0;">${escapeHtml(dec.executive_rationale)}</p>
          <p style="margin:6px 0 0;font-size:12px;color:var(--muted);"><strong>Reference Clinical Outcome:</strong> ${escapeHtml(target.documented_clinical_summary)}</p>
        </div>
        ${sectionHtml}
      `;

      document.querySelectorAll(".claim-card").forEach(card => {
        card.onclick = () => {
          state.selectedClaimId = card.dataset.cid;
          renderMain();
        };
      });

      renderInspector(target, dos);
    }

    function renderInspector(target, dos) {
      const claim = dos.claims.find(c => c.claim_id === state.selectedClaimId) || dos.claims[0];
      const aud = claim.audit;
      const packArt = target.literature.find(a => a.pmid === aud.pmid);

      let sourceBlockHtml = "";
      if (packArt) {
        const sentsHtml = packArt.sentences.map(s => {
          const isMatch = aud.evidport_admitted && (
            (claim.sentence_index && s.index === claim.sentence_index) ||
            (aud.matched_stored_quote && (
              s.text.includes(aud.matched_stored_quote) ||
              aud.matched_stored_quote.includes(s.text)
            ))
          );
          return `<span class="sent-span ${isMatch ? 'matched' : ''}"><span class="sent-idx">[S${s.index}]</span>${escapeHtml(s.text)}</span> `;
        }).join("");
        sourceBlockHtml = `
          <div style="margin-top:10px;font-size:12px;color:var(--muted);">
            <strong>Pinned Europe PMC Source:</strong> PMID ${escapeHtml(packArt.pmid)}${packArt.pmcid ? ' · ' + escapeHtml(packArt.pmcid) : ''} (${packArt.pub_year})<br>
            <em>${escapeHtml(packArt.title)}</em><br>
            <code style="font-size:11px;">SHA-256: ${packArt.abstract_sha256.slice(0, 24)}…</code>
          </div>
          <div class="source-box">${sentsHtml}</div>
        `;
      } else if (aud.pmid_verified && aud.source_title) {
        sourceBlockHtml = `
          <div style="margin-top:10px;font-size:12px;color:var(--muted);">
            <strong>Live PubMed Lookup:</strong> PMID ${escapeHtml(aud.pmid)} · <em>${escapeHtml(aud.source_title)}</em><br>
            <code style="font-size:11px;">SHA-256: ${(aud.source_sha256 || '').slice(0, 24)}</code>
          </div>
          <div class="source-box">
            ${aud.evidport_admitted
              ? `<span class="sent-span matched">${escapeHtml(aud.matched_stored_quote)}</span>`
              : `<span style="color:var(--danger);font-weight:600;">Model's typed quote was NOT found verbatim in PMID ${escapeHtml(aud.pmid)}'s abstract:</span><br>"${escapeHtml(claim.verbatim_quote)}"`}
          </div>
        `;
      } else {
        sourceBlockHtml = `
          <div class="source-box" style="border-color:#fecdca;background:#fef3f2;color:#912018;">
            <strong>Unverified / Fabricated Citation:</strong> Cited PMID <code>${escapeHtml(claim.pmid || 'None')}</code> failed provenance verification (<code>${escapeHtml(aud.evidport_route)}</code>).<br><br>
            <em>Model's unverified quote:</em> "${escapeHtml(claim.verbatim_quote || 'None')}"
          </div>
        `;
      }

      const organs = ["heart", "brain", "liver", "bone_marrow_blood", "small_intestine", "lung", "kidney"];
      const organBars = organs.map(org => {
        const val = Number(target.expression.vital_organ_tpm[org] || 0);
        const w = Math.min(100, Math.round((Math.log10(val + 1) / 2.5) * 100));
        return `
          <div>
            <div style="display:flex;justify-content:space-between;">
              <span>${escapeHtml(org.replace("_", "/"))}</span>
              <strong>${val.toFixed(1)} TPM</strong>
            </div>
            <div class="bar-track"><div class="bar-fill ${val >= 25 ? 'high' : ''}" style="width:${w}%"></div></div>
          </div>
        `;
      }).join("");

      document.getElementById("claimInspector").innerHTML = `
        <div style="font-size:12px;text-transform:uppercase;color:var(--muted);font-weight:700;">Selected Claim · ${escapeHtml(claim.claim_id)} (${escapeHtml(claim.section)})</div>
        <div style="font-weight:600;margin:4px 0 8px;">${escapeHtml(claim.statement)}</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
          <span class="badge ${aud.evidport_admitted ? 'b-ok' : 'b-fail'}">EvidPort: ${escapeHtml(aud.evidport_route)}</span>
          <span class="badge ${aud.status === 'verified' ? 'b-ok' : 'b-fail'}">BEV027: ${escapeHtml(aud.bev027_label)} (${escapeHtml(aud.bev027_reason)})</span>
        </div>
        <div style="font-size:12px;background:#f4f7f5;padding:8px 10px;border-radius:6px;">
          <strong>Submitted Quote:</strong> "${escapeHtml(claim.verbatim_quote || '—')}"
        </div>
        ${sourceBlockHtml}
        <hr style="border:none;border-top:1px solid var(--border);margin:16px 0 12px;">
        <div style="font-size:12px;text-transform:uppercase;color:var(--rail);font-weight:700;">GTEx / HPA Vital-Organ Expression (${escapeHtml(target.symbol)})</div>
        <div style="font-size:12px;color:var(--muted);margin-top:2px;">Specificity: ${escapeHtml(target.expression.rna_tissue_specificity)} (${escapeHtml(target.expression.rna_tissue_distribution)})</div>
        <div class="organ-bars">${organBars}</div>
        <div style="margin-top:12px;font-size:12px;color:var(--muted);">
          <strong>STRING Partners:</strong> ${escapeHtml(target.mechanism.string_interactors.map(i => i.partner_symbol).join(", ") || "—")}
        </div>
      `;
    }

    function renderBenchTable() {
      const tbody = document.querySelector("#benchTable tbody");
      tbody.innerHTML = DATA.benchmark.runs.map(r => {
        const m = r.metrics;
        const isG = r.arm === "evidport_grounded";
        return `
          <tr class="${isG ? 'grounded-row' : ''}">
            <td>${escapeHtml(r.display_name)}</td>
            <td><span class="badge ${isG ? 'b-ok' : 'b-warn'}">${isG ? 'EvidPort + BEV027' : 'Naked LLM'}</span></td>
            <td>${pct(m.citation_fabrication_or_unverified_rate.value)}</td>
            <td>${pct(m.evidport_bev027_grounding_pass_rate.value)}</td>
            <td>${pct(m.quantitative_metric_accuracy.value)}</td>
            <td>${pct(m.safety_red_flag_recall.value)}</td>
            <td>${m.go_nogo_discrimination.auroc.toFixed(3)}</td>
            <td>${m.go_nogo_discrimination.brier_score.toFixed(4)}</td>
          </tr>
        `;
      }).join("");
    }

    document.getElementById("armToggle").querySelectorAll("button").forEach(btn => {
      btn.onclick = () => {
        state.arm = btn.dataset.arm;
        document.getElementById("armToggle").querySelectorAll("button").forEach(b => b.classList.toggle("active", b === btn));
        renderMain();
      };
    });

    document.getElementById("cohortFilters").querySelectorAll("button").forEach(btn => {
      btn.onclick = () => {
        state.groupFilter = btn.dataset.group;
        document.getElementById("cohortFilters").querySelectorAll("button").forEach(b => b.classList.toggle("active", b === btn));
        renderTargetList();
      };
    });

    document.getElementById("searchBox").oninput = (e) => {
      state.query = e.target.value;
      renderTargetList();
    };

    renderHeaderKpis();
    renderVendorButtons();
    renderTargetList();
    renderMain();
    renderBenchTable();
  </script>
</body>
</html>
"""


def write_explorer_html(
    output_html: Path,
    cohort: TargetCohortFile,
    packs: dict[str, EvidencePack],
    benchmark_report: dict[str, Any],
    audited_list: list[AuditedDossier],
) -> None:
    output_html.parent.mkdir(parents=True, exist_ok=True)
    bundle = build_explorer_bundle(cohort, packs, benchmark_report, audited_list)
    # Escape `</script` inside embedded JSON so HTML parser never terminates early
    bundle_json = json.dumps(bundle, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    html_text = HTML_TEMPLATE.replace("__BUNDLE_JSON__", bundle_json)
    output_html.write_text(html_text, encoding="utf-8")
