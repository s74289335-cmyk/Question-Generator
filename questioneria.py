"""CLI entry point for Questioneria.

Usage:
    python questioneria.py                          # interactive menu
    python questioneria.py --count 10               # balanced batch across all domains
    python questioneria.py --count 6 --domains tsd,percentage,mixture
    python questioneria.py --per-domain tsd=3,work=2,simple_interest=4
    python questioneria.py --infinite               # stream questions (Ctrl+C to stop)
    python questioneria.py --serve --port 8000      # launch the web UI
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path

from questioneria import GenerationPipeline, save_batch
from questioneria.domain_specs import DOMAIN_KEYS
from questioneria.server import serve


def _print_question(number: int, question) -> None:
    print(f"\n[OK] Question #{number} ({question.domain} / {question.difficulty})")
    print(f"     {question.question}")
    print(f"     Options: {question.options}")
    print(f"     Correct answer: {question.options[question.answer_index]}")
    print(f"     Derivation: {question.hidden_derivation}")
    for solver in question.validation["solvers"]:
        print(f"     Solver {solver['agent']} [{solver['method']}]: "
              f"{solver['answer_value']} -> {solver['reasoning']}")


def run_batch(
    pipeline: GenerationPipeline,
    out_dir: Path,
    count: int | None = None,
    domains: list[str] | None = None,
    per_domain: dict[str, int] | None = None,
) -> None:
    total = sum(per_domain.values()) if per_domain else count
    print(f"\nGenerating {total} cross-validated question(s)...")
    result = pipeline.generate_batch(count=count, domains=domains, per_domain=per_domain)
    paths = save_batch(result, out_dir)
    stats = result.stats
    print(f"\nAccepted: {stats['accepted']}/{stats['requested']} "
          f"| Attempts: {stats['attempts']} "
          f"| Acceptance rate: {stats['acceptance_rate']:.0%}")
    print("By domain:", ", ".join(f"{k}: {v}" for k, v in stats["by_domain"].items()))
    print(f"\nSaved:\n  {paths['questions']}\n  {paths['logs']}\n  {paths['quiz']}")
    print("\nOpen quiz_single.html in your browser, or run --serve for the full UI.")


def run_infinite(pipeline: GenerationPipeline, out_dir: Path, domains: list[str] | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "generated_questions.jsonl"
    print("\n--- Infinite Mode (Ctrl+C to stop) ---")
    count = 0
    try:
        for question, _record in pipeline.stream(domains=domains):
            count += 1
            _print_question(count, question)
            with jsonl_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(asdict(question)) + "\n")
    except KeyboardInterrupt:
        print("\nStopped by user.")
    print(f"Generated {count} unique validated question(s) -> {jsonl_path}")


def _parse_domains(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    items = [d.strip() for d in raw.split(",") if d.strip()]
    unknown = set(items) - set(DOMAIN_KEYS)
    if unknown:
        raise ValueError(f"Unknown domain(s): {', '.join(sorted(unknown))}. Choose from: {', '.join(DOMAIN_KEYS)}")
    return items


def _parse_per_domain(raw: str | None) -> dict[str, int] | None:
    if not raw:
        return None
    result: dict[str, int] = {}
    for part in raw.split(","):
        key, _, value = part.strip().partition("=")
        key = key.strip()
        if key not in DOMAIN_KEYS:
            raise ValueError(f"Unknown domain '{key}'. Choose from: {', '.join(DOMAIN_KEYS)}")
        result[key] = int(value)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Questioneria multi-agent question generator")
    parser.add_argument("--count", type=int, help="Generate N unique questions (balanced batch)")
    parser.add_argument("--domains", help="Comma-separated domain keys to include")
    parser.add_argument("--per-domain", help="Exact counts, e.g. tsd=3,work=2,mixture=4")
    parser.add_argument("--infinite", action="store_true", help="Stream questions until Ctrl+C")
    parser.add_argument("--serve", action="store_true", help="Launch the web UI")
    default_port = int(os.environ.get("PORT", "8000"))
    default_host = os.environ.get("HOST", "0.0.0.0" if "PORT" in os.environ else "127.0.0.1")
    parser.add_argument("--host", default=default_host, help="Bind address (Render sets 0.0.0.0)")
    parser.add_argument("--port", type=int, default=default_port, help="Port (Render sets $PORT)")
    parser.add_argument("--seed", type=int, help="Seed the generator for reproducible runs")
    parser.add_argument("--max-attempts", type=int, help="Attempt budget for a batch run")
    parser.add_argument("--out", type=Path, default=Path("."), help="Output directory")
    args = parser.parse_args()

    if args.serve:
        serve(host=args.host, port=args.port, out_dir=args.out)
        return

    try:
        domains = _parse_domains(args.domains)
        per_domain = _parse_per_domain(args.per_domain)
    except ValueError as exc:
        parser.error(str(exc))

    active = domains or (list(per_domain) if per_domain else None)
    pipeline = GenerationPipeline(seed=args.seed, max_attempts=args.max_attempts, domains=active)

    if per_domain:
        run_batch(pipeline, args.out, per_domain=per_domain)
    elif args.count is not None:
        run_batch(pipeline, args.out, count=args.count, domains=domains)
    elif args.infinite:
        run_infinite(pipeline, args.out, domains=domains)
    else:
        print("\nQUESTIONERIA QUESTION GENERATOR")
        print("--------------------------------")
        print("1. Infinite Question Generation (Loop Mode)")
        print("2. Generate Fixed Number of Questions (Batch Mode)")
        print("3. Launch Web UI\n")
        print("Domains:", ", ".join(f"{k} ({DOMAIN_KEYS.index(k) + 1})" for k in DOMAIN_KEYS))
        mode = input("Enter choice (1, 2 or 3): ").strip()
        if mode == "3":
            serve(host=args.host, port=args.port, out_dir=args.out)
        elif mode == "1":
            chosen = input("Domains (comma-separated keys, or Enter for all): ").strip()
            run_infinite(pipeline, args.out, domains=_parse_domains(chosen))
        elif mode == "2":
            chosen = input("Domains (comma-separated keys, or Enter for all): ").strip()
            num = int(input("\nHow many questions do you want? "))
            run_batch(pipeline, args.out, count=num, domains=_parse_domains(chosen))
        else:
            print("Invalid choice")


if __name__ == "__main__":
    main()
