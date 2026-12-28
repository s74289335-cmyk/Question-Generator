"""Orchestration layer connecting the generator, solver and validator agents."""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

from .domain_specs import DOMAIN_SPECS, DOMAIN_KEYS
from .generator import QuestionGeneratorAgent
from .models import AttemptRecord, Question
from .quiz import build_quiz_html
from .solvers import run_solvers
from .validator import SmartValidator


@dataclass
class BatchResult:
    questions: List[Question]
    records: List[AttemptRecord]
    stats: Dict[str, object] = field(default_factory=dict)


class GenerationPipeline:
    """Generate -> blind-solve -> validate -> recycle invalid/duplicates."""

    def __init__(
        self,
        seed: Optional[int] = None,
        max_attempts: Optional[int] = None,
        domains: Optional[List[str]] = None,
    ):
        self.seed = seed
        self.generator = QuestionGeneratorAgent(seed=seed, domains=domains)
        self.validator = SmartValidator()
        self.max_attempts = max_attempts
        self.seen: set[str] = set()
        self._seen_by_domain: Dict[str, int] = {k: 0 for k in DOMAIN_KEYS}

    @property
    def active_domains(self) -> List[str]:
        return list(self.generator.domains)

    def domain_capacities(self) -> Dict[str, int]:
        return {k: len(DOMAIN_SPECS[k].params) for k in self.active_domains}

    def capacity(self) -> int:
        return sum(self.domain_capacities().values())

    def _build_plan(
        self,
        count: Optional[int],
        domains: Optional[List[str]],
        per_domain: Optional[Dict[str, int]],
    ) -> Dict[str, int]:
        allowed = set(self.active_domains)
        if per_domain is not None:
            unknown = set(per_domain) - allowed
            if unknown:
                raise ValueError(f"Domain(s) not enabled: {', '.join(sorted(unknown))}")
            plan = {k: v for k, v in per_domain.items() if v > 0}
            if not plan:
                raise ValueError("per_domain must request at least one question")
        else:
            if count is None or count < 1:
                raise ValueError("count must be at least 1")
            selected = list(domains) if domains else self.active_domains
            unknown = set(selected) - allowed
            if unknown:
                raise ValueError(f"Domain(s) not enabled: {', '.join(sorted(unknown))}")
            if not selected:
                raise ValueError("Select at least one domain")
            base, remainder = divmod(count, len(selected))
            plan = {
                d: base + (1 if i < remainder else 0)
                for i, d in enumerate(selected)
            }

        for domain, needed in plan.items():
            remaining = len(DOMAIN_SPECS[domain].params) - self._seen_by_domain.get(domain, 0)
            if needed > remaining:
                raise ValueError(
                    f"Domain '{domain}': requested {needed} unique questions, "
                    f"only {remaining} remain"
                )
        return plan

    def _attempt(self, attempt_no: int, domain: Optional[str] = None):
        question = self.generator.generate(domain)
        results = run_solvers(question.raw_problem())
        validation = self.validator.validate(question, results)
        key = question.meta["type"]
        is_duplicate = question.question in self.seen
        approved = validation.is_valid and not is_duplicate
        reason = (
            "Duplicate question (already generated)"
            if validation.is_valid and is_duplicate
            else validation.reason
        )
        record = AttemptRecord(
            attempt=attempt_no,
            domain=key,
            question=question.question,
            valid=validation.is_valid,
            accepted=approved,
            reason=reason,
            checks=validation.checks,
            solver_results=results,
        )
        if approved:
            question.validation = {
                "reason": record.reason,
                "checks": record.checks,
                "solvers": [asdict(r) for r in record.solver_results],
            }
            self.seen.add(question.question)
            self._seen_by_domain[key] = self._seen_by_domain.get(key, 0) + 1
        return question, record, approved

    def generate_batch(
        self,
        count: Optional[int] = None,
        domains: Optional[List[str]] = None,
        per_domain: Optional[Dict[str, int]] = None,
    ) -> BatchResult:
        plan = self._build_plan(count, domains, per_domain)
        total_requested = sum(plan.values())
        budget = self.max_attempts or max(100, total_requested * 12)
        accepted: List[Question] = []
        records: List[AttemptRecord] = []

        for domain, target in plan.items():
            produced = 0
            while produced < target and len(records) < budget:
                question, record, approved = self._attempt(len(records) + 1, domain)
                records.append(record)
                if approved:
                    accepted.append(question)
                    produced += 1

        # Mix domains in the quiz while keeping seeded runs reproducible
        random.Random(self.seed).shuffle(accepted)
        stats = {
            "requested": total_requested,
            "accepted": len(accepted),
            "rejected": len(records) - len(accepted),
            "attempts": len(records),
            "acceptance_rate": round(len(accepted) / len(records), 4) if records else 0.0,
            "plan": plan,
            "by_domain": {
                d: sum(1 for q in accepted if q.meta["type"] == d)
                for d in DOMAIN_KEYS
                if any(q.meta["type"] == d for q in accepted)
            },
            "capacity": self.capacity(),
            "domains": self.active_domains,
        }
        return BatchResult(questions=accepted, records=records, stats=stats)

    def stream(
        self,
        max_questions: Optional[int] = None,
        domains: Optional[List[str]] = None,
    ) -> Iterator[Tuple[Question, AttemptRecord]]:
        """Yield approved unique questions until capacity or limit."""
        selected = list(domains) if domains else self.active_domains
        unknown = set(selected) - set(self.active_domains)
        if unknown:
            raise ValueError(f"Domain(s) not enabled: {', '.join(sorted(unknown))}")
        produced = 0
        attempt_no = 0
        while max_questions is None or produced < max_questions:
            if all(self._seen_by_domain.get(d, 0) >= len(DOMAIN_SPECS[d].params) for d in selected):
                return
            attempt_no += 1
            domain = selected[(attempt_no - 1) % len(selected)]
            question, record, approved = self._attempt(attempt_no, domain)
            if approved:
                produced += 1
                yield question, record


def save_batch(result: BatchResult, out_dir: Path = Path(".")) -> Dict[str, Path]:
    """Persist accepted questions, full audit trail and deployable HTML quiz."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "questions": out_dir / "accepted_questions.json",
        "logs": out_dir / "generation_logs.json",
        "quiz": out_dir / "quiz_single.html",
    }
    paths["questions"].write_text(
        json.dumps([asdict(q) for q in result.questions], indent=2), encoding="utf-8"
    )
    paths["logs"].write_text(
        json.dumps(
            {"stats": result.stats, "attempts": [asdict(r) for r in result.records]},
            indent=2,
        ),
        encoding="utf-8",
    )
    build_quiz_html(result.questions, paths["quiz"])
    return paths
