"""What each suspect carries between turns: what was asked, what they answered,
what the village told them, how much they trust the investigator, and what they
have already given away.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TRUST_MIN = -2
TRUST_MAX = 3


@dataclass
class Memory:
    suspect_id: str
    turns: list[dict] = field(default_factory=list)  # {"q": str, "a": str}
    hearsay: list[dict] = field(default_factory=list)  # {"from": str, "line": str, "turn": int}
    trust: int = 0
    revealed: set[str] = field(default_factory=set)
    cracked: bool = False

    def add_turn(self, question: str, answer: str) -> None:
        self.turns.append({"q": question, "a": answer})

    def add_hearsay(self, speaker: str, line: str, turn: int) -> None:
        self.hearsay.append({"from": speaker, "line": line, "turn": turn})
        self.hearsay = self.hearsay[-8:]

    def bump_trust(self, delta: int) -> None:
        self.trust = max(TRUST_MIN, min(TRUST_MAX, self.trust + delta))

    def reveal(self, fact_id: str) -> None:
        self.revealed.add(fact_id)

    def gate_open(self, gate: str) -> bool:
        if gate == "open":
            return True
        if gate == "asked":
            return True
        if gate == "trust1":
            return self.trust >= 1
        if gate == "trust2":
            return self.trust >= 2
        if gate == "crack":
            return self.cracked
        return False

    def recent_turns(self, n: int = 4) -> list[dict]:
        return self.turns[-n:]
