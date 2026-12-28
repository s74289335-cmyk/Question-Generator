"""Data contracts shared by the Questioneria agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from .domain_specs import Domain


@dataclass(frozen=True)
class RawProblem:
    """The ONLY view of a problem given to independent solver agents.

    Deliberately excludes generator metadata, hidden derivation and the
    answer index so solvers cannot cheat by reading the generator's answer.
    """

    text: str
    options: List[str]
    problem_id: str = ""


@dataclass(frozen=True)
class ParsedProblem:
    """Entities and domain inferred independently from the word-problem text."""

    domain: str
    values: Dict[str, int]
    spec: "Domain"


@dataclass
class SolverResult:
    agent: str
    method: str
    success: bool
    answer_value: Optional[float]
    chosen_index: Optional[int]
    reasoning: str


@dataclass
class ValidationResult:
    is_valid: bool
    reason: str
    checks: Dict[str, bool] = field(default_factory=dict)


@dataclass
class Question:
    id: str
    domain: str
    difficulty: str
    question: str
    options: List[str]
    answer_index: int
    hidden_derivation: str
    meta: Dict[str, Any]
    validation: Dict[str, Any] = field(default_factory=dict)

    def raw_problem(self) -> RawProblem:
        """Create the blind input handed to the solver agents."""
        return RawProblem(
            text=self.question,
            options=list(self.options),
            problem_id=self.id,
        )


@dataclass
class AttemptRecord:
    attempt: int
    domain: str
    question: str
    valid: bool
    accepted: bool
    reason: str
    checks: Dict[str, bool] = field(default_factory=dict)
    solver_results: List[SolverResult] = field(default_factory=list)
