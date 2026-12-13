"""The claim ledger.

Every statement a suspect makes that matters is written down here as structured
data: either a *fact* they revealed, or a *statement* about one of their topics
(where they were, what they touched). Contradictions are found by comparing
values in code, never by asking a model how it feels about the testimony.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Claim:
    id: str
    turn: int
    speaker: str
    kind: str  # "fact" or "statement"
    quote: str
    fact: str | None = None
    topic: str | None = None
    value: str | None = None
    contradicts: str | None = None  # id of the earlier claim this one contradicts

    @property
    def is_contradiction(self) -> bool:
        return self.contradicts is not None

    def as_row(self) -> dict:
        return {
            "id": self.id,
            "turn": self.turn,
            "speaker": self.speaker,
            "kind": self.kind,
            "fact": self.fact or "",
            "topic": self.topic or "",
            "value": self.value or "",
            "quote": self.quote,
            "contradicts": self.contradicts or "",
        }


@dataclass
class Ledger:
    claims: list[Claim] = field(default_factory=list)
    _n: int = 0

    def _next_id(self) -> str:
        self._n += 1
        return f"C{self._n}"

    def add_fact(self, turn: int, speaker: str, fact: str, quote: str) -> Claim:
        claim = Claim(id=self._next_id(), turn=turn, speaker=speaker, kind="fact", fact=fact, quote=quote)
        self.claims.append(claim)
        return claim

    def add_statement(self, turn: int, speaker: str, topic: str, value: str, quote: str) -> Claim:
        prior = self.latest_statement(speaker, topic)
        contradicts = None
        if prior is not None and prior.value != value:
            contradicts = prior.id
        claim = Claim(
            id=self._next_id(),
            turn=turn,
            speaker=speaker,
            kind="statement",
            topic=topic,
            value=value,
            quote=quote,
            contradicts=contradicts,
        )
        self.claims.append(claim)
        return claim

    def latest_statement(self, speaker: str, topic: str) -> Claim | None:
        found = None
        for c in self.claims:
            if c.kind == "statement" and c.speaker == speaker and c.topic == topic:
                found = c
        return found

    def statements_for(self, speaker: str) -> dict[str, Claim]:
        """The current account of each topic for one speaker (latest wins)."""
        out: dict[str, Claim] = {}
        for c in self.claims:
            if c.kind == "statement" and c.speaker == speaker:
                out[c.topic or ""] = c
        return out

    def facts_revealed(self) -> set[str]:
        return {c.fact for c in self.claims if c.kind == "fact" and c.fact}

    def by_id(self, claim_id: str) -> Claim | None:
        for c in self.claims:
            if c.id == claim_id:
                return c
        return None

    def claims_by(self, speaker: str) -> list[Claim]:
        return [c for c in self.claims if c.speaker == speaker]

    def contradictions(self) -> list[Claim]:
        return [c for c in self.claims if c.is_contradiction]

    def story_changed(self, speaker: str) -> bool:
        return any(c.is_contradiction for c in self.claims if c.speaker == speaker)

    def evidence_claims(self) -> list[Claim]:
        """Claims the player can cite at an accusation: revealed facts only."""
        return [c for c in self.claims if c.kind == "fact"]

    def as_rows(self) -> list[dict]:
        return [c.as_row() for c in self.claims]
