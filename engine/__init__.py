"""Crosscheck engine: a fixed case, LLM suspects, a deterministic ledger and grader."""

from .case import Case, CaseError, load_case
from .game import Game
from .grading import grade

__all__ = ["Case", "CaseError", "load_case", "Game", "grade"]
