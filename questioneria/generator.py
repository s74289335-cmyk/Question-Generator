"""Multi-Question Generator Agent (domain-aware).

Generates candidates from any combination of the 10 registered domains using
exact terminating-decimal answers so independent solvers can agree without
rounding ambiguity. Generator metadata is NEVER handed to solver agents.
"""

from __future__ import annotations

import random
import uuid
from fractions import Fraction
from typing import Callable, Dict, List, Optional, Sequence

from .domain_specs import DOMAIN_KEYS, DOMAIN_SPECS, format_exact
from .models import Question

DOMAINS = DOMAIN_KEYS
DOMAIN_LABELS = {key: spec.label for key, spec in DOMAIN_SPECS.items()}
PARAMETER_SPACE = {key: spec.params for key, spec in DOMAIN_SPECS.items()}


class QuestionGeneratorAgent:
    """Produces candidate questions; validation is delegated to other agents."""

    def __init__(self, seed: Optional[int] = None, domains: Optional[Sequence[str]] = None):
        self.rng = random.Random(seed)
        self.domains: List[str] = list(domains) if domains else list(DOMAIN_KEYS)
        unknown = set(self.domains) - set(DOMAIN_KEYS)
        if unknown:
            raise ValueError(f"Unknown domain(s): {', '.join(sorted(unknown))}")
        if not self.domains:
            raise ValueError("At least one domain must be enabled")
        self._domain_cursor = 0

    def next_domain(self) -> str:
        domain = self.domains[self._domain_cursor % len(self.domains)]
        self._domain_cursor += 1
        return domain

    def generate(self, domain: Optional[str] = None) -> Question:
        key = domain or self.next_domain()
        spec = DOMAIN_SPECS[key]
        params = self.rng.choice(spec.params)
        values = spec.values_from_params(params)
        answer = spec.answer(values)

        text = spec.text(values)
        options = self._build_options(answer)
        question = Question(
            id=str(uuid.uuid4()),
            domain=spec.label,
            difficulty=spec.difficulty,
            question=text,
            options=options,
            answer_index=options.index(format_exact(answer)),
            hidden_derivation=spec.derivation(values, answer),
            meta={"type": key, **spec.meta(params), "unit": spec.unit},
        )
        return question

    def _build_options(self, answer: Fraction) -> List[str]:
        """Four distinct, exact-decimal, positive options spaced >= 0.1 apart."""
        correct = format_exact(answer)
        options = {correct}
        steps = list(range(1, 61))
        self.rng.shuffle(steps)
        for step in steps:
            if len(options) == 4:
                break
            for sign in (1, -1):
                candidate = answer + Fraction(sign * step, 10)
                if candidate > 0:
                    options.add(format_exact(candidate))
                if len(options) == 4:
                    break
        result = list(options)
        self.rng.shuffle(result)
        return result
