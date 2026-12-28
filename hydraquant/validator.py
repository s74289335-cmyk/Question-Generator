"""Smart Validator Agent.

Approves a question only when all three blind solver agents agree 100% AND
integrity checks pass (option sanity, domain/label match, derivation consensus,
unambiguous distractors).
"""

from __future__ import annotations

from fractions import Fraction
from typing import Dict, List

from .domain_specs import format_exact
from .models import Question, SolverResult, ValidationResult
from .parser import exact_answer, parse_options, parse_problem

NUMERIC_TOLERANCE = 1e-6


def _numeric_agreement(results: List[SolverResult]) -> bool:
    values = [r.answer_value for r in results]
    if any(v is None for v in values):
        return False
    nums = [float(v) for v in values]
    return (max(nums) - min(nums)) <= NUMERIC_TOLERANCE * max(1.0, abs(nums[0]))


def agreement_value(results: List[SolverResult]) -> float | None:
    values = [r.answer_value for r in results if r.answer_value is not None]
    if len(values) != 3:
        return None
    return sum(values) / len(values)


def format_exact_or_str(value: Fraction) -> str:
    try:
        return format_exact(value)
    except ValueError:
        return str(float(value))


class SmartValidator:
    """Strict gatekeeper; every check must pass for approval."""

    def validate(self, question: Question, results: List[SolverResult]) -> ValidationResult:
        checks: Dict[str, bool] = {}

        checks["three_solvers_succeeded"] = (
            len(results) == 3 and all(r.success for r in results)
        )
        indices = [r.chosen_index for r in results]
        checks["option_agreement"] = (
            all(i is not None for i in indices) and len(set(indices)) == 1
        )
        checks["numeric_agreement"] = _numeric_agreement(results)

        try:
            parsed = parse_problem(question.question)
            options = parse_options(question.options)
            expected = exact_answer(parsed)
            checks["options_well_formed"] = True
            checks["text_matches_domain"] = (
                parsed.domain == question.meta.get("type")
                and parsed.spec.label == question.domain
            )
            checks["derivation_consensus"] = (
                indices[0] is not None
                and options[indices[0]] == expected
                and agreement_value(results) is not None
                and abs(float(expected) - agreement_value(results))
                <= NUMERIC_TOLERANCE * max(1.0, abs(float(expected)))
                and format_exact_or_str(expected) in question.hidden_derivation
            )
            if indices[0] is not None:
                gap = min(
                    abs(opt - options[indices[0]])
                    for j, opt in enumerate(options)
                    if j != indices[0]
                )
                checks["distractors_unambiguous"] = gap >= Fraction(1, 100)
            else:
                checks["distractors_unambiguous"] = False
        except (ValueError, ZeroDivisionError, IndexError):
            checks["options_well_formed"] = False
            checks["text_matches_domain"] = False
            checks["derivation_consensus"] = False
            checks["distractors_unambiguous"] = False

        failed = [name for name, passed in checks.items() if not passed]
        if failed:
            return ValidationResult(False, "Failed checks: " + ", ".join(failed), checks)
        return ValidationResult(True, "All three solvers agree; question approved", checks)
