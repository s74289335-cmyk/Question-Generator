"""Three independent solver agents, now domain-generic.

Each agent receives only a RawProblem (question text + options) and re-parses
the statement itself. The three methods are intentionally different:

  Agent A - Closed-form algebra using floating-point arithmetic
  Agent B - Exact rational computation using fractions.Fraction
  Agent C - Constraint satisfaction by substituting every option into the
            physical equation implied by the text (requires a unique match)
"""

from __future__ import annotations

from fractions import Fraction
from typing import Callable, List, Optional

from .models import ParsedProblem, RawProblem, SolverResult
from .parser import constraint_residual, parse_options, parse_problem

NUMERIC_TOLERANCE = 1e-6


def _fail(agent: str, method: str, error: Exception) -> SolverResult:
    return SolverResult(agent, method, False, None, None, f"Error: {error}")


def _closest_index(values: List[float], target: float) -> Optional[int]:
    if not values:
        return None
    tol = NUMERIC_TOLERANCE * max(1.0, abs(target))
    diffs = sorted((abs(v - target), i) for i, v in enumerate(values))
    if diffs[0][0] > tol:
        return None
    if len(diffs) > 1 and diffs[1][0] <= tol:
        return None  # ambiguous: two options are equally valid
    return diffs[0][1]


class SolverA:
    """Agent A: closed-form algebraic formula, floating-point arithmetic."""

    agent = "A"
    method = "Closed-form algebra"

    def solve(self, problem: RawProblem) -> SolverResult:
        try:
            parsed = parse_problem(problem.text)
            values = [float(o) for o in problem.options]
            target = parsed.spec.algebraic(parsed.values)
            idx = _closest_index(values, target)
            if idx is None:
                return SolverResult(
                    self.agent, self.method, False, None, None,
                    f"No unique option matches computed value {target:.6f}",
                )
            return SolverResult(
                self.agent,
                self.method,
                True,
                values[idx],
                idx,
                f"Closed-form algebraic evaluation gives {target:.6f}",
            )
        except Exception as exc:
            return _fail(self.agent, self.method, exc)


class SolverB:
    """Agent B: exact rational computation, no floating point."""

    agent = "B"
    method = "Exact rational arithmetic"

    def solve(self, problem: RawProblem) -> SolverResult:
        try:
            parsed: ParsedProblem = parse_problem(problem.text)
            options = parse_options(problem.options)
            exact_value, reasoning = parsed.spec.exact(parsed.values)
            matches = [i for i, opt in enumerate(options) if opt == exact_value]
            if len(matches) != 1:
                return SolverResult(
                    self.agent, self.method, False, None, None,
                    f"Exact result {exact_value} has {len(matches)} matching options",
                )
            idx = matches[0]
            return SolverResult(self.agent, self.method, True, float(options[idx]), idx, reasoning)
        except Exception as exc:
            return _fail(self.agent, self.method, exc)


class SolverC:
    """Agent C: option substitution / constraint verification."""

    agent = "C"
    method = "Constraint verification"

    def solve(self, problem: RawProblem) -> SolverResult:
        try:
            parsed = parse_problem(problem.text)
            options = parse_options(problem.options)
            matches = [
                (i, opt)
                for i, opt in enumerate(options)
                if constraint_residual(parsed, opt) == 0
            ]
            if len(matches) != 1:
                return SolverResult(
                    self.agent, self.method, False, None, None,
                    f"{len(matches)} options satisfy the problem constraint "
                    f"(expected exactly 1)",
                )
            idx, value = matches[0]
            return SolverResult(
                self.agent,
                self.method,
                True,
                float(value),
                idx,
                f"Substitution check: only option {value} satisfies {parsed.spec.equation} exactly",
            )
        except Exception as exc:
            return _fail(self.agent, self.method, exc)


SOLVER_AGENTS: List[Callable[[RawProblem], SolverResult]] = [
    SolverA().solve,
    SolverB().solve,
    SolverC().solve,
]


def run_solvers(problem: RawProblem) -> List[SolverResult]:
    """Run all three blind solver agents on the same RawProblem."""
    return [solver(problem) for solver in SOLVER_AGENTS]
