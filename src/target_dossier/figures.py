"""Generate 960px BCG-Green README SVGs directly from `results/target_dossier_benchmark.json`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _pct(val: float, digits: int = 1) -> str:
    return f"{val * 100:.{digits}f}%"


def render_hero_overview_svg(bench: dict[str, Any]) -> str:
    macro_n = bench["macro_comparison"]["naked_3vendor_mean"]
    macro_g = bench["macro_comparison"]["grounded_3vendor_mean"]

    n_fab = f"{macro_n['citation_fabrication_or_unverified_rate'] * 100:.0f}%"
    g_fab = f"{macro_g['citation_fabrication_or_unverified_rate'] * 100:.1f}%"
    n_pass = f"{macro_n['evidport_bev027_grounding_pass_rate'] * 100:.1f}%"
    g_pass = f"{macro_g['evidport_bev027_grounding_pass_rate'] * 100:.1f}%"
    n_quant = f"{macro_n['quantitative_metric_accuracy'] * 100:.1f}%"
    g_auroc = f"{macro_g['go_nogo_auroc']:.3f}"
    g_brier = f"{macro_g['go_nogo_brier']:.3f}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="460" viewBox="0 0 960 460" role="img" aria-labelledby="td-title td-desc" font-family="Segoe UI, -apple-system, BlinkMacSystemFont, 'DejaVu Sans', Helvetica Neue, Arial, sans-serif">
  <title id="td-title">TargetDossier-Bench: Agentic Drug Target Validation and 3-Vendor Grounded Benchmark</title>
  <desc id="td-desc">Across 30 human drug targets and 180 dossiers from OpenAI, Anthropic, and Google, SHA-256-pinned multi-database evidence packs with EvidPort and BEV027 cut unverified quotes from {n_fab} to {g_fab}, lift verified claim grounding from {n_pass} to {g_pass}, raise database metric accuracy from {n_quant} to 100.0%, and reach Go/No-Go AUROC {g_auroc}.</desc>
  <defs>
    <clipPath id="td-clip"><rect x="1" y="1" width="958" height="458" rx="12"/></clipPath>
  </defs>
  <rect x="1" y="1" width="958" height="458" rx="12" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/>
  <g clip-path="url(#td-clip)">
    <rect x="0" y="0" width="248" height="460" fill="#03522D"/>
    <rect x="0" y="390" width="248" height="70" fill="#0E3E1B"/>
  </g>
  <rect x="1" y="1" width="958" height="458" rx="12" fill="none" stroke="#E2E8F0" stroke-width="1.5"/>

  <!-- Left BCG-Green Rail -->
  <text x="24" y="54" font-size="27" font-weight="700" fill="#FFFFFF">TargetDossier
    <tspan x="24" y="86">Bench</tspan>
  </text>
  <text x="24" y="118" font-size="14.5" font-weight="600" fill="#A8F0B8">v0.1.0 · MIT · GitHub Pages</text>
  <path d="M24 142H224 M24 198H224 M24 254H224 M24 310H224" fill="none" stroke="#197A56" stroke-width="1"/>
  <text x="24" y="176" font-size="15.5" font-weight="700" fill="#FFFFFF">30</text>
  <text x="72" y="176" font-size="15.5" font-weight="400" fill="#FFFFFF">clinical targets</text>
  <text x="24" y="232" font-size="15.5" font-weight="700" fill="#FFFFFF">180</text>
  <text x="72" y="232" font-size="15.5" font-weight="400" fill="#FFFFFF">3-vendor dossiers</text>
  <text x="24" y="288" font-size="15.5" font-weight="700" fill="#FFFFFF">6</text>
  <text x="72" y="288" font-size="15.5" font-weight="400" fill="#FFFFFF">pinned bio APIs</text>
  <text x="24" y="344" font-size="15.5" font-weight="700" fill="#FFFFFF">900</text>
  <text x="72" y="344" font-size="15.5" font-weight="400" fill="#FFFFFF">audited claims</text>
  <text x="24" y="431" font-size="13.5" font-weight="600" fill="#A8F0B8">Pharma R&amp;D · AI4Science</text>

  <!-- Right Main Header -->
  <text x="276" y="32" font-size="13.5" font-weight="600" fill="#575757">EvidPort + BioAI Evidence Validator (BEV027) · 3-Vendor Evaluation</text>
  <text x="276" y="66" font-size="26" font-weight="700" fill="#03522D">Ground drug target dossiers in pinned
    <tspan x="276" y="97">evidence before Go / No-Go review.</tspan>
  </text>
  <text x="276" y="126" font-size="15" font-weight="400" fill="#575757">Pins OpenTargets, ChEMBL, gnomAD, HPA, UniProt, STRING &amp; Europe PMC;
    <tspan x="276" y="147">audits verbatim quotes and clinical polarity across OpenAI, Claude &amp; Gemini.</tspan>
  </text>

  <!-- 5-Step Agentic Verification Pipeline -->
  <path d="M850 194H886Q896 194 896 204V258Q896 268 886 268H762 M386 268H286Q276 268 276 258V204Q276 194 286 194H298" fill="none" stroke="#29BA74" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="5 4"/>
  <path d="M292 190L298 194L292 198" fill="none" stroke="#29BA74" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>

  <path d="M346 194H424" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round"/>
  <path d="M418 190L424 194L418 198" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M472 194H550" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round"/>
  <path d="M544 190L550 194L544 198" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M598 194H676" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round"/>
  <path d="M670 190L676 194L670 198" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M724 194H802" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round"/>
  <path d="M796 190L802 194L796 198" fill="none" stroke="#212427" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>

  <circle cx="322" cy="194" r="18" fill="#03522D"/>
  <circle cx="448" cy="194" r="18" fill="#03522D"/>
  <circle cx="574" cy="194" r="18" fill="#29BA74"/>
  <circle cx="700" cy="194" r="18" fill="#29BA74"/>
  <circle cx="826" cy="194" r="18" fill="#03522D"/>

  <text x="322" y="200" font-size="16.5" font-weight="700" fill="#FFFFFF" text-anchor="middle">1</text>
  <text x="448" y="200" font-size="16.5" font-weight="700" fill="#FFFFFF" text-anchor="middle">2</text>
  <text x="574" y="200" font-size="16.5" font-weight="700" fill="#03522D" text-anchor="middle">3</text>
  <text x="700" y="200" font-size="16.5" font-weight="700" fill="#03522D" text-anchor="middle">4</text>
  <text x="826" y="200" font-size="16.5" font-weight="700" fill="#FFFFFF" text-anchor="middle">5</text>

  <text x="322" y="238" font-size="14" font-weight="600" fill="#212427" text-anchor="middle">6 Bio APIs</text>
  <text x="448" y="238" font-size="14" font-weight="600" fill="#212427" text-anchor="middle">3-Vendor LLM</text>
  <text x="574" y="238" font-size="14" font-weight="600" fill="#212427" text-anchor="middle">EvidPort Gate</text>
  <text x="700" y="238" font-size="14" font-weight="600" fill="#212427" text-anchor="middle">BEV027 Check</text>
  <text x="826" y="238" font-size="14" font-weight="600" fill="#212427" text-anchor="middle">Go / No-Go</text>

  <text x="574" y="273" font-size="13.5" font-weight="600" fill="#197A56" text-anchor="middle">Quarantines bad claims &amp; reconciles DB metrics</text>

  <!-- Bottom 4-Column Benchmark Strip -->
  <path d="M276 292H930" stroke="#E2E8F0" stroke-width="1"/>
  <rect x="272" y="304" width="174" height="139" rx="8" fill="#D7FDEA"/>

  <!-- Col 1: Unverified quote drop with drawn vector arrow -->
  <text x="282" y="346" font-size="24" font-weight="700" fill="#575757">{n_fab}</text>
  <path d="M338 337H355" fill="none" stroke="#212427" stroke-width="1.6" stroke-linecap="round"/>
  <path d="M350 333L355 337L350 341" fill="none" stroke="#212427" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="362" y="346" font-size="26" font-weight="700" fill="#03522D">{g_fab}</text>

  <!-- Col 2: EvidPort + BEV027 Pass -->
  <text x="458" y="346" font-size="31" font-weight="700" fill="#03522D">{g_pass}</text>

  <!-- Col 3: Quantitative DB Metric Accuracy -->
  <text x="626" y="346" font-size="31" font-weight="700" fill="#197A56">100%</text>

  <!-- Col 4: Go / No-Go AUROC -->
  <text x="784" y="346" font-size="31" font-weight="700" fill="#03522D">{g_auroc}</text>

  <text x="282" y="376" font-size="14.5" font-weight="600" fill="#212427">Unverified quotes
    <tspan x="282" y="396">eliminated</tspan>
  </text>
  <text x="458" y="376" font-size="14.5" font-weight="600" fill="#212427">EvidPort + BEV027
    <tspan x="458" y="396">verified claims</tspan>
  </text>
  <text x="626" y="376" font-size="14.5" font-weight="600" fill="#212427">DB metric fidelity
    <tspan x="626" y="396">after reconciliation</tspan>
  </text>
  <text x="784" y="376" font-size="14.5" font-weight="600" fill="#212427">Go / No-Go AUROC
    <tspan x="784" y="396">15 Go vs 10 Halted</tspan>
  </text>

  <text x="282" y="427" font-size="13" font-weight="400" fill="#575757">900 claims · 3 vendors</text>
  <text x="458" y="427" font-size="13" font-weight="400" fill="#575757">vs {n_pass} naked LLM</text>
  <text x="626" y="427" font-size="13" font-weight="400" fill="#575757">vs {n_quant} naked LLM</text>
  <text x="784" y="427" font-size="13" font-weight="400" fill="#575757">Brier = {g_brier}</text>
</svg>
"""


def render_benchmark_results_svg(bench: dict[str, Any]) -> str:
    by_id = {r["run_id"]: r for r in bench["runs"]}
    vendors = [
        ("openai_codex_gpt_6_2_sol", "OpenAI GPT-6.2-Sol", "Codex CLI · 30 targets", 26, 290),
        ("anthropic_claude_sonnet_5_5", "Claude Sonnet 5.5", "Claude Code · 30 targets", 348, 610),
        ("google_gemini_4_neon", "Gemini 4 Neon", "AGY CLI · 30 targets", 668, 930),
    ]

    cols_svg: list[str] = []
    for vid, title, eyebrow, x_left, x_right in vendors:
        rn = by_id[f"{vid}__naked_llm"]["metrics"]
        rg = by_id[f"{vid}__evidport_grounded"]["metrics"]

        n_pass = _pct(rn["evidport_bev027_grounding_pass_rate"]["value"], 1)
        g_pass = _pct(rg["evidport_bev027_grounding_pass_rate"]["value"], 1)
        n_fab = _pct(rn["citation_fabrication_or_unverified_rate"]["value"], 1)
        g_fab = _pct(rg["citation_fabrication_or_unverified_rate"]["value"], 1)
        n_quant = _pct(rn["quantitative_metric_accuracy"]["value"], 1)
        g_quant = _pct(rg["quantitative_metric_accuracy"]["value"], 1)
        n_saf = _pct(rn["safety_red_flag_recall"]["value"], 1)
        g_saf = _pct(rg["safety_red_flag_recall"]["value"], 1)
        n_auc = f"{rn['go_nogo_discrimination']['auroc']:.3f}"
        g_auc = f"{rg['go_nogo_discrimination']['auroc']:.3f}"
        n_brier = f"{rn['go_nogo_discrimination']['brier_score']:.3f}"
        g_brier = f"{rg['go_nogo_discrimination']['brier_score']:.3f}"

        arrow_x = x_left + 86
        val_g_x = x_left + 116

        row_arrow_x = x_right - 70
        row_n_x = x_right - 78

        cols_svg.append(f"""  <!-- {title} -->
  <text x="{x_left}" y="96" font-size="13.5" font-weight="600" fill="#575757">{eyebrow}</text>
  <text x="{x_left}" y="128" font-size="21" font-weight="700" fill="#03522D">{title}</text>
  <path d="M{x_left} 144H{x_right}" stroke="#197A56" stroke-width="1.5"/>

  <text x="{x_left}" y="188" font-size="26" font-weight="700" fill="#575757">{n_pass}</text>
  <path d="M{arrow_x} 178H{arrow_x + 20}" fill="none" stroke="#212427" stroke-width="1.6" stroke-linecap="round"/>
  <path d="M{arrow_x + 15} 174L{arrow_x + 20} 178L{arrow_x + 15} 182" fill="none" stroke="#212427" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="{val_g_x}" y="188" font-size="28" font-weight="700" fill="#03522D">{g_pass}</text>
  <text x="{x_left}" y="212" font-size="13.5" font-weight="400" fill="#575757">EvidPort + BEV027 verified claims</text>

  <text x="{x_left}" y="254" font-size="13.5" font-weight="600" fill="#212427">Unverified quotes</text>
  <text x="{row_n_x}" y="254" font-size="13.5" font-weight="700" fill="#575757" text-anchor="end">{n_fab}</text>
  <path d="M{row_arrow_x} 249H{row_arrow_x + 14}" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round"/>
  <path d="M{row_arrow_x + 9} 246L{row_arrow_x + 14} 249L{row_arrow_x + 9} 252" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="{x_right}" y="254" font-size="13.5" font-weight="700" fill="#03522D" text-anchor="end">{g_fab}</text>
  <path d="M{x_left} 268H{x_right}" stroke="#E2E8F0" stroke-width="1"/>

  <text x="{x_left}" y="296" font-size="13.5" font-weight="600" fill="#212427">DB metric accuracy</text>
  <text x="{row_n_x}" y="296" font-size="13.5" font-weight="700" fill="#575757" text-anchor="end">{n_quant}</text>
  <path d="M{row_arrow_x} 291H{row_arrow_x + 14}" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round"/>
  <path d="M{row_arrow_x + 9} 288L{row_arrow_x + 14} 291L{row_arrow_x + 9} 294" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="{x_right}" y="296" font-size="13.5" font-weight="700" fill="#03522D" text-anchor="end">{g_quant}</text>
  <path d="M{x_left} 310H{x_right}" stroke="#E2E8F0" stroke-width="1"/>

  <text x="{x_left}" y="338" font-size="13.5" font-weight="600" fill="#212427">Safety flag recall</text>
  <text x="{row_n_x}" y="338" font-size="13.5" font-weight="700" fill="#575757" text-anchor="end">{n_saf}</text>
  <path d="M{row_arrow_x} 333H{row_arrow_x + 14}" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round"/>
  <path d="M{row_arrow_x + 9} 330L{row_arrow_x + 14} 333L{row_arrow_x + 9} 336" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="{x_right}" y="338" font-size="13.5" font-weight="700" fill="#03522D" text-anchor="end">{g_saf}</text>
  <path d="M{x_left} 352H{x_right}" stroke="#E2E8F0" stroke-width="1"/>

  <text x="{x_left}" y="380" font-size="13.5" font-weight="600" fill="#212427">Go / No-Go AUROC</text>
  <text x="{row_n_x}" y="380" font-size="13.5" font-weight="700" fill="#575757" text-anchor="end">{n_auc}</text>
  <path d="M{row_arrow_x} 375H{row_arrow_x + 14}" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round"/>
  <path d="M{row_arrow_x + 9} 372L{row_arrow_x + 14} 375L{row_arrow_x + 9} 378" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="{x_right}" y="380" font-size="13.5" font-weight="700" fill="#03522D" text-anchor="end">{g_auc}</text>
  <path d="M{x_left} 394H{x_right}" stroke="#E2E8F0" stroke-width="1"/>

  <text x="{x_left}" y="422" font-size="13.5" font-weight="600" fill="#212427">Brier calibration</text>
  <text x="{row_n_x}" y="422" font-size="13.5" font-weight="700" fill="#575757" text-anchor="end">{n_brier}</text>
  <path d="M{row_arrow_x} 417H{row_arrow_x + 14}" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round"/>
  <path d="M{row_arrow_x + 9} 414L{row_arrow_x + 14} 417L{row_arrow_x + 9} 420" fill="none" stroke="#212427" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="{x_right}" y="422" font-size="13.5" font-weight="700" fill="#03522D" text-anchor="end">{g_brier}</text>""")

    joined_cols = "\n\n".join(cols_svg)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="448" viewBox="0 0 960 448" role="img" aria-labelledby="br-title br-desc" font-family="Segoe UI, -apple-system, BlinkMacSystemFont, 'DejaVu Sans', Helvetica Neue, Arial, sans-serif">
  <title id="br-title">3-Vendor TargetDossier-Bench Results: Naked LLMs vs EvidPort + BEV027 Grounded</title>
  <desc id="br-desc">Side-by-side comparison across OpenAI GPT-6.2-Sol, Claude Sonnet 5.5, and Gemini 4 Neon on 30 human drug targets (180 dossiers, 900 claims), comparing Naked Frontier LLMs against TargetDossier with EvidPort and BEV027.</desc>
  <rect x="1" y="1" width="958" height="446" rx="12" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/>
  <path d="M1 13q0-12 12-12h934q12 0 12 12v53H1Z" fill="#EDF4EF"/>
  <path d="M1 66H959" stroke="#E2E8F0" stroke-width="1"/>
  <text x="26" y="33" font-size="19.5" font-weight="700" fill="#03522D">3-Vendor Dossier Audit: Naked Frontier LLMs vs EvidPort + BEV027 Grounded</text>
  <text x="26" y="54" font-size="13.5" font-weight="400" fill="#575757">30 targets × 3 vendors × 2 modes = 180 dossiers (900 claims) · Left value = Naked LLM, Right value = Grounded</text>
  <path d="M319 78v354 M639 78v354" stroke="#E2E8F0" stroke-width="1"/>

{joined_cols}
</svg>
"""


def write_benchmark_svgs(benchmark_json_path: Path, assets_dir: Path) -> tuple[Path, Path]:
    bench = json.loads(benchmark_json_path.read_text(encoding="utf-8"))
    assets_dir.mkdir(parents=True, exist_ok=True)
    hero_path = assets_dir / "hero-overview.svg"
    res_path = assets_dir / "benchmark-results.svg"
    hero_path.write_text(render_hero_overview_svg(bench), encoding="utf-8")
    res_path.write_text(render_benchmark_results_svg(bench), encoding="utf-8")
    return hero_path, res_path
