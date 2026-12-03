"""CLI entrypoint for TargetDossier-Bench (`target-dossier`)."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from .collectors.pipeline import load_cohort
from .explorer import write_explorer_html
from .figures import write_benchmark_svgs
from .models import AuditedDossier, EvidencePack
from .scoring import save_benchmark_outputs


def default_scratch_dir() -> Path:
    return Path(tempfile.gettempdir()) / "target_dossier_runs"


def load_packs(cohort_path: Path, packs_dir: Path) -> dict[str, EvidencePack]:
    cohort = load_cohort(cohort_path)
    return {
        t.symbol: EvidencePack.model_validate(
            json.loads((packs_dir / f"{t.symbol}.json").read_text(encoding="utf-8"))
        )
        for t in cohort.targets
    }


def main(argv: list[str] | None = None) -> int:
    _pkg_root = Path(__file__).resolve().parents[2]
    repo_root = _pkg_root if (_pkg_root / "data" / "targets_cohort.json").is_file() else Path.cwd()
    parser = argparse.ArgumentParser(prog="target-dossier", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_col = sub.add_parser("collect", help="Fetch and SHA-256-pin multi-database evidence packs.")
    p_col.add_argument("--cohort", type=Path, default=repo_root / "data" / "targets_cohort.json")
    p_col.add_argument("--packs-dir", type=Path, default=repo_root / "data" / "evidence_packs")
    p_col.add_argument("--scratch-dir", type=Path, default=default_scratch_dir())
    p_col.add_argument("--workers", type=int, default=6)

    p_run = sub.add_parser("run-benchmark", help="Run all 180 3-vendor dossiers, audit, and score.")
    p_run.add_argument("--cohort", type=Path, default=repo_root / "data" / "targets_cohort.json")
    p_run.add_argument("--packs-dir", type=Path, default=repo_root / "data" / "evidence_packs")
    p_run.add_argument("--results-dir", type=Path, default=repo_root / "results")
    p_run.add_argument("--docs-html", type=Path, default=repo_root / "docs" / "index.html")
    p_run.add_argument("--assets-dir", type=Path, default=repo_root / "docs" / "assets")
    p_run.add_argument("--scratch-dir", type=Path, default=default_scratch_dir())
    p_run.add_argument("--workers", type=int, default=5)
    p_run.add_argument("--timeout", type=int, default=150)

    p_exp = sub.add_parser("build-explorer", help="Rebuild static HTML explorer offline from results.")
    p_exp.add_argument("--cohort", type=Path, default=repo_root / "data" / "targets_cohort.json")
    p_exp.add_argument("--packs-dir", type=Path, default=repo_root / "data" / "evidence_packs")
    p_exp.add_argument("--results-dir", type=Path, default=repo_root / "results")
    p_exp.add_argument("--docs-html", type=Path, default=repo_root / "docs" / "index.html")
    p_exp.add_argument("--assets-dir", type=Path, default=repo_root / "docs" / "assets")

    args = parser.parse_args(argv)

    if args.command == "collect":
        from .collectors.pipeline import collect_all_packs

        collect_all_packs(
            args.cohort,
            args.packs_dir,
            args.scratch_dir / "raw_api",
            workers=args.workers,
        )
        return 0

    if args.command == "run-benchmark":
        from .llm_runner import generate_all_180_dossiers
        from .scoring import score_all_dossiers

        cohort = load_cohort(args.cohort)
        packs = load_packs(args.cohort, args.packs_dir)
        dossiers = generate_all_180_dossiers(
            list(packs.values()),
            args.scratch_dir,
            workers_per_vendor=args.workers,
            timeout=args.timeout,
        )
        report, audited = score_all_dossiers(
            cohort,
            packs,
            dossiers,
            raw_cache_dir=args.scratch_dir / "raw_api",
        )
        save_benchmark_outputs(args.results_dir, report, audited)
        write_explorer_html(args.docs_html, cohort, packs, report, audited)
        write_benchmark_svgs(args.results_dir / "target_dossier_benchmark.json", args.assets_dir)
        print(
            f"Saved benchmark results to {args.results_dir}, explorer to {args.docs_html}, "
            f"and SVGs to {args.assets_dir}"
        )
        return 0

    if args.command == "build-explorer":
        cohort = load_cohort(args.cohort)
        packs = load_packs(args.cohort, args.packs_dir)
        report = json.loads((args.results_dir / "target_dossier_benchmark.json").read_text(encoding="utf-8"))
        audited: list[AuditedDossier] = []
        with (args.results_dir / "audited_dossiers.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    row = json.loads(line)
                    row.pop("vendor_label", None)
                    audited.append(AuditedDossier.model_validate(row))
        write_explorer_html(args.docs_html, cohort, packs, report, audited)
        write_benchmark_svgs(args.results_dir / "target_dossier_benchmark.json", args.assets_dir)
        print(f"Rebuilt offline explorer at {args.docs_html} and SVGs at {args.assets_dir}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
