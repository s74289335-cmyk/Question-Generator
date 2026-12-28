"""Independent word-problem parser used by all solver agents.

Domain and entities are inferred from the raw question text alone; no solver
receives generator metadata.
"""

from __future__ import annotations

import re
from fractions import Fraction
from typing import List

from .domain_specs import DOMAIN_SPECS, Domain
from .models import ParsedProblem


def parse_problem(text: str) -> ParsedProblem:
    """Infer domain and extract numeric entities from question text only."""
    clean = " ".join(text.split())
    for key, spec in DOMAIN_SPECS.items():
        match = spec.pattern.fullmatch(clean)
        if match:
            values = dict(zip(spec.parse_keys, (int(n) for n in match.groups())))
            if 0 in values.values():
                raise ValueError("Invalid zero-valued quantity in problem text")
            try:
                answer = spec.answer(values)
            except ZeroDivisionError as exc:
                raise ValueError("Invalid parameters in problem text") from exc
            if answer <= 0:
                raise ValueError("Non-physical problem parameters")
            return ParsedProblem(domain=key, values=values, spec=spec)
    raise ValueError("Unrecognised word-problem text")


def parse_options(options: List[str]) -> List[Fraction]:
    """Parse option strings as exact rationals (no binary float rounding)."""
    if len(options) != 4:
        raise ValueError("Exactly four options are required")
    parsed: List[Fraction] = []
    for opt in options:
        try:
            value = Fraction(str(opt).strip())
        except (ValueError, ZeroDivisionError) as exc:
            raise ValueError(f"Non-numeric option: {opt!r}") from exc
        if value <= 0:
            raise ValueError(f"Non-positive option: {opt!r}")
        parsed.append(value)
    if len(set(parsed)) != 4:
        raise ValueError("Duplicate options")
    return parsed


def constraint_residual(parsed: ParsedProblem, candidate: Fraction) -> Fraction:
    """Exact residual of the physical constraint implied by the text."""
    return parsed.spec.residual(parsed.values, candidate)


def exact_answer(parsed: ParsedProblem) -> Fraction:
    """Exact rational solution derived from the word-problem statement."""
    return parsed.spec.answer(parsed.values)


def get_spec(domain: str) -> Domain:
    return DOMAIN_SPECS[domain]
