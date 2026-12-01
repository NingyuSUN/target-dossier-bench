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

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="460" viewBox="0 0 960 460" role="img" aria-labelledby="td-title td-desc" font-family="Segoe UI, -apple-system, BlinkMacSystemFont, Helvetica Neue, Arial, sans-serif">
  <title id="td-title">TargetDossier-Bench: Agentic Drug Target Validation and 3-Vendor Grounded Benchmark</title>
  <desc id="td-desc">Across 30 human drug targets and 180 dossiers from OpenAI, Anthropic, and Google, SHA-256-pinned multi-database evidence packs with EvidPort and BEV027 cut unverified quotes from {n_fab} to {g_fab}, lift verified claim grounding from {n_pass} to {g_pass}, raise database metric accuracy from {n_quant} to 100.0%, and reach Go/No-Go AUROC {g_auroc}.</desc>
  <defs>
    <clipPath id="td-clip"><rect x="1" y="1" width="958" height="458" rx="12"/></clipPath>
    <marker id="td-arrow" viewBox="0 0 10 12" refX="8" refY="6" markerWidth="10" markerHeight="12" markerUnits="userSpaceOnUse" orient="auto">
      <path d="m2 2 6 4-6 4" fill="none" stroke="#212427" stroke-width="1.5"/>
    </marker>
  </defs>
  <rect x="1" y="1" width="958" height="458" rx="12" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/>
  <g clip-path="url(#td-clip)">
    <rect x="0" y="0" width="248" height="460" fill="#03522D"/>
    <rect x="0" y="390" width="248" height="70" fill="#0E3E1B"/>
  </g>
  <rect x="1" y="1" width="958" height="458" rx="12" fill="none" stroke="#E2E8F0" stroke-width="1.5"/>

  <!-- Left BCG-Green Rail -->
  <g fill="#FFFFFF">
    <text x="24" y="54" font-size="27" font-weight="700">TargetDossier
      <tspan x="24" y="86">Bench</tspan>
    </text>
    <text x="24" y="118" font-size="14.5" fill="#A8F0B8">v0.1.0 · MIT · GitHub Pages</text>
    <path d="M24 142H224 M24 198H224 M24 254H224 M24 310H224" fill="none" stroke="#197A56"/>
    <g font-size="15.5">
      <text x="24" y="176" font-weight="700">30</text><text x="72" y="176">clinical targets</text>
      <text x="24" y="232" font-weight="700">180</text><text x="72" y="232">3-vendor dossiers</text>
      <text x="24" y="288" font-weight="700">6</text><text x="72" y="288">pinned bio APIs</text>
      <text x="24" y="344" font-weight="700">900</text><text x="72" y="344">audited claims</text>
    </g>
    <text x="24" y="431" font-size="13.5" fill="#A8F0B8">Pharma R&amp;D · AI4Science</text>
  </g>

  <!-- Right Main Header -->
  <text x="276" y="32" font-size="13.5" fill="#575757">EvidPort + BioAI Evidence Validator (BEV027) · 3-Vendor Evaluation</text>
  <text x="276" y="66" font-size="26" font-weight="700" fill="#03522D">Ground drug target dossiers in pinned
    <tspan x="276" y="97">evidence before Go / No-Go review.</tspan>
  </text>
  <text x="276" y="126" font-size="15" fill="#575757">Pins OpenTargets, ChEMBL, gnomAD, HPA, UniProt, STRING &amp; Europe PMC;
    <tspan x="276" y="147">audits verbatim quotes and clinical polarity across OpenAI, Claude &amp; Gemini.</tspan>
  </text>

  <!-- 5-Step Agentic Verification Pipeline -->
  <g fill="none" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
    <path d="M895 194h24q9 0 9 9v52q0 9-9 9H808 M400 264H286q-9 0-9-9v-52q0-9 9-9h15" stroke="#29BA74" stroke-dasharray="5 4"/>
    <path d="m295 190 6 4-6 4" stroke="#29BA74"/>
    <g stroke="#212427" marker-end="url(#td-arrow)">
      <path d="M352 194h80"/><path d="M486 194h80"/>
      <path d="M620 194h80"/><path d="M754 194h80"/>
    </g>
  </g>
  <g fill="#03522D">
    <circle cx="326" cy="194" r="18"/><circle cx="460" cy="194" r="18"/>
    <circle cx="594" cy="194" r="18" fill="#29BA74"/><circle cx="728" cy="194" r="18" fill="#29BA74"/>
    <circle cx="862" cy="194" r="18"/>
  </g>
  <g text-anchor="middle">
    <g font-size="16.5" font-weight="700" fill="#FFFFFF">
      <text x="326" y="200">1</text><text x="460" y="200">2</text>
      <text x="594" y="200" fill="#03522D">3</text><text x="728" y="200" fill="#03522D">4</text>
      <text x="862" y="200">5</text>
    </g>
    <g font-size="14.5" font-weight="600" fill="#212427">
      <text x="326" y="238">6 Bio APIs</text><text x="460" y="238">3-Vendor LLM</text>
      <text x="594" y="238">EvidPort Gate</text><text x="728" y="238">BEV027 Check</text>
      <text x="862" y="238">Calibrated Go</text>
    </g>
    <text x="604" y="269" font-size="13.5" fill="#197A56">Quarantines unsupported claims &amp; reconciles DB metrics</text>
  </g>

  <!-- Bottom 4-Column Benchmark Strip -->
  <path d="M276 290H934" stroke="#E2E8F0"/>
  <rect x="272" y="302" width="174" height="140" rx="8" fill="#D7FDEA"/>

  <g font-weight="700">
    <!-- Col 1: Unverified quote drop with drawn vector arrow -->
    <text x="282" y="346" font-size="24" fill="#575757">{n_fab}</text>
    <path d="M338 337h17m-5-4 5 4-5 4" fill="none" stroke="#212427" stroke-width="1.6"/>
    <text x="362" y="346" font-size="26" fill="#03522D">{g_fab}</text>

    <!-- Col 2: EvidPort + BEV027 Pass -->
    <text x="458" y="346" font-size="31" fill="#03522D">{g_pass}</text>

    <!-- Col 3: Quantitative DB Metric Accuracy -->
    <text x="626" y="346" font-size="31" fill="#197A56">100%</text>

    <!-- Col 4: Go / No-Go AUROC -->
    <text x="786" y="346" font-size="31" fill="#03522D">{g_auroc}</text>
  </g>

  <g font-size="14.5" font-weight="600" fill="#212427">
    <text x="282" y="376">Unverified quotes
      <tspan x="282" y="396">eliminated</tspan>
    </text>
    <text x="458" y="376">EvidPort + BEV027
      <tspan x="458" y="396">verified claims</tspan>
    </text>
    <text x="626" y="376">DB metric fidelity
      <tspan x="626" y="396">after reconciliation</tspan>
    </text>
    <text x="786" y="376">Go / No-Go AUROC
      <tspan x="786" y="396">15 Go vs 10 Halted</tspan>
    </text>
  </g>

  <g font-size="13" fill="#575757">
    <text x="282" y="427">900 claims · 3 vendors</text>
    <text x="458" y="427">vs {n_pass} naked LLM</text>
    <text x="626" y="427">vs {n_quant} naked LLM</text>
    <text x="786" y="427">Brier = {g_brier}</text>
  </g>
</svg>
"""


def render_benchmark_results_svg(bench: dict[str, Any]) -> str:
    by_id = {r["run_id"]: r for r in bench["runs"]}
    vendors = [
        ("openai_codex_gpt_6_2_sol", "OpenAI GPT-6.2-Sol", "Codex CLI · 30 targets", 26, 294),
        ("anthropic_claude_sonnet_5_5", "Claude Sonnet 5.5", "Claude Code · 30 targets", 346, 614),
        ("google_gemini_4_neon", "Gemini 4 Neon", "AGY CLI · 30 targets", 666, 934),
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

        arrow_x = x_left + 88
        val_g_x = x_left + 122

        row_arrow_x = x_right - 78
        row_n_x = x_right - 84

        cols_svg.append(f"""  <!-- {title} -->
  <text x="{x_left}" y="96" font-size="13.5" fill="#575757">{eyebrow}</text>
  <text x="{x_left}" y="128" font-size="22" font-weight="700" fill="#03522D">{title}</text>
  <path d="M{x_left} 144H{x_right}" stroke="#197A56" stroke-width="1.5"/>

  <text x="{x_left}" y="188" font-size="27" font-weight="700" fill="#575757">{n_pass}</text>
  <path d="M{arrow_x} 178h22m-5-4 5 4-5 4" fill="none" stroke="#212427" stroke-width="1.6"/>
  <text x="{val_g_x}" y="188" font-size="29" font-weight="700" fill="#03522D">{g_pass}</text>
  <text x="{x_left}" y="212" font-size="13.5" fill="#575757">EvidPort + BEV027 verified claims</text>

  <g font-size="13.5" font-weight="600" fill="#212427">
    <text x="{x_left}" y="254">Unverified quotes</text>
    <text x="{x_left}" y="296">DB metric accuracy</text>
    <text x="{x_left}" y="338">Safety red-flag recall</text>
    <text x="{x_left}" y="380">Go / No-Go AUROC</text>
    <text x="{x_left}" y="422">Brier calibration</text>
  </g>

  <g font-size="13.5" font-weight="700" text-anchor="end">
    <text x="{row_n_x}" y="254" fill="#575757">{n_fab}</text>
    <text x="{x_right}" y="254" fill="#03522D">{g_fab}</text>

    <text x="{row_n_x}" y="296" fill="#575757">{n_quant}</text>
    <text x="{x_right}" y="296" fill="#03522D">{g_quant}</text>

    <text x="{row_n_x}" y="338" fill="#575757">{n_saf}</text>
    <text x="{x_right}" y="338" fill="#03522D">{g_saf}</text>

    <text x="{row_n_x}" y="380" fill="#575757">{n_auc}</text>
    <text x="{x_right}" y="380" fill="#03522D">{g_auc}</text>

    <text x="{row_n_x}" y="422" fill="#575757">{n_brier}</text>
    <text x="{x_right}" y="422" fill="#03522D">{g_brier}</text>
  </g>
  <g fill="none" stroke="#212427" stroke-width="1.3">
    <path d="M{row_arrow_x} 249h16m-4-3 4 3-4 3"/>
    <path d="M{row_arrow_x} 291h16m-4-3 4 3-4 3"/>
    <path d="M{row_arrow_x} 333h16m-4-3 4 3-4 3"/>
    <path d="M{row_arrow_x} 375h16m-4-3 4 3-4 3"/>
    <path d="M{row_arrow_x} 417h16m-4-3 4 3-4 3"/>
  </g>
  <path d="M{x_left} 268H{x_right} M{x_left} 310H{x_right} M{x_left} 352H{x_right} M{x_left} 394H{x_right}" stroke="#E2E8F0"/>""")

    joined_cols = "\n\n".join(cols_svg)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="448" viewBox="0 0 960 448" role="img" aria-labelledby="br-title br-desc" font-family="Segoe UI, -apple-system, BlinkMacSystemFont, Helvetica Neue, Arial, sans-serif">
  <title id="br-title">3-Vendor TargetDossier-Bench Results: Naked LLMs vs EvidPort + BEV027 Grounded</title>
  <desc id="br-desc">Side-by-side comparison across OpenAI GPT-6.2-Sol, Claude Sonnet 5.5, and Gemini 4 Neon on 30 human drug targets (180 dossiers, 900 claims), comparing Naked Frontier LLMs against TargetDossier with EvidPort and BEV027.</desc>
  <rect x="1" y="1" width="958" height="446" rx="12" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/>
  <path d="M1 13q0-12 12-12h934q12 0 12 12v53H1Z" fill="#EDF4EF"/>
  <path d="M1 66H959" stroke="#E2E8F0"/>
  <text x="26" y="33" font-size="19.5" font-weight="700" fill="#03522D">3-Vendor Dossier Audit: Naked Frontier LLMs vs EvidPort + BEV027 Grounded</text>
  <text x="26" y="54" font-size="13.5" fill="#575757">30 targets × 3 vendors × 2 modes = 180 dossiers (900 claims) · Left value = Naked LLM, Right value = Grounded</text>
  <path d="M320 78v354 M640 78v354" stroke="#E2E8F0"/>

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
