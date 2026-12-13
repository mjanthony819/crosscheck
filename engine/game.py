"""Game state: who has been spoken to, what was said, who whispers to whom,
and the accusation at the end.

The game owns the ledger and the memories. It never decides guilt; it records
what was said and hands the accusation to the grader.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .case import Case
from .grading import Verdict, grade
from .interrogation import TurnResult, build_system, build_user, parse_turn
from .ledger import Claim, Ledger
from .llm import LLMError
from .memory import Memory

WHISPER_EVERY = 2  # player turns between village whispers
HINT_AFTER = (8, 14, 20, 28)


@dataclass
class Whisper:
    turn: int
    speaker: str
    speaker_name: str
    target: str
    target_name: str
    line: str

    def as_dict(self) -> dict:
        return {
            "turn": self.turn,
            "speaker": self.speaker,
            "speaker_name": self.speaker_name,
            "target": self.target,
            "target_name": self.target_name,
            "line": self.line,
        }


@dataclass
class Game:
    case: Case
    llm: object
    seed: int = 7
    ledger: Ledger = field(default_factory=Ledger)
    memories: dict[str, Memory] = field(default_factory=dict)
    turn: int = 0
    whispers: list[Whisper] = field(default_factory=list)
    spoken: set[str] = field(default_factory=set)
    verdict: Verdict | None = None
    errors: list[str] = field(default_factory=list)
    _rng: random.Random = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.memories:
            self.memories = {s.id: Memory(s.id) for s in self.case.suspects}
        self._rng = random.Random(self.seed)

    # ---------------------------------------------------------------- reading
    def memory(self, suspect_id: str) -> Memory:
        return self.memories[suspect_id]

    def opening(self, suspect_id: str) -> str:
        suspect = self.case.suspect(suspect_id)
        if suspect_id in self.spoken:
            return ""
        self.spoken.add(suspect_id)
        return suspect.opening

    def hint(self) -> str | None:
        index = sum(1 for t in HINT_AFTER if self.turn >= t)
        if index == 0 or index > len(self.case.hints):
            return None
        return self.case.hints[index - 1]

    def next_hint_at(self) -> int | None:
        for t in HINT_AFTER:
            if self.turn < t:
                return t
        return None

    # ------------------------------------------------------------- one turn
    def ask(self, suspect_id: str, question: str) -> dict:
        """One question to one suspect. Returns everything the UI needs."""
        question = (question or "").strip()
        if not question:
            raise ValueError("empty question")
        if self.verdict is not None:
            raise RuntimeError("the case is already closed")

        suspect = self.case.suspect(suspect_id)
        memory = self.memory(suspect_id)
        self.turn += 1
        system = build_system(self.case, suspect, memory, self.ledger)
        out = {"reply": "", "claims": [], "error": None, "turn": self.turn, "whisper": None}
        try:
            raw = self.llm.chat_json(system, build_user(question))
            result: TurnResult = parse_turn(self.case, suspect, raw.data, memory, self.ledger, self.turn)
        except LLMError as exc:
            self.errors.append(str(exc))
            out["error"] = "The room goes quiet. (The village line is busy; ask again.)"
            out["reply"] = out["error"]
            self.turn -= 1
            return out

        memory.add_turn(question, result.reply)
        memory.bump_trust(result.trust_delta)
        out["reply"] = result.reply
        out["claims"] = [
            {"id": c.id, "kind": c.kind, "fact": c.fact, "topic": c.topic, "value": c.value, "quote": c.quote,
             "contradiction": c.is_contradiction}
            for c in result.claims
        ]
        out["trust"] = memory.trust
        if self.turn % WHISPER_EVERY == 0:
            try:
                out["whisper"] = self.whisper()
            except LLMError as exc:
                self.errors.append(f"whisper: {exc}")
        return out

    # -------------------------------------------------------------- whispers
    def whisper(self) -> dict | None:
        """Two villagers talk about what you have been asking. Recorded, never graded."""
        spoken = [s for s in self.case.suspects if self.memory(s.id).turns]
        speaker = self._rng.choice(spoken) if spoken else self._rng.choice(list(self.case.suspects))
        others = [s for s in self.case.suspects if s.id != speaker.id]
        target = self._rng.choice(others)

        memory = self.memory(speaker.id)
        last_q = memory.turns[-1]["q"] if memory.turns else "what the mill was like that night"
        last_a = memory.turns[-1]["a"] if memory.turns else ""
        rel = speaker.relationships.get(target.id, "")
        system = f"""You are {speaker.name} in {self.case.setting}
{speaker.persona}

You are speaking privately to {target.name}, in the village, out of the investigator's hearing.
How you feel about {target.name}: {rel}

WHAT YOU ARE HIDING: {speaker.guilt}
HOW YOU HANDLE PRESSURE: {speaker.pressure_rule}

The investigator from the county has just been questioning you. He asked: "{last_q}"
You answered him: "{last_a}"

Now you are alone with {target.name} and you speak to them directly, in one sentence, in your own voice.
Begin by making clear that it was the man from the county asking. You may complain, boast, fish for
reassurance, warn them, or lie about what you told him. Do not give away what you are hiding unless you
think {target.name} already knows it. Do not narrate and do not put words in {target.name}'s mouth; speak.

RETURN ONLY THIS JSON:
{{"line": "<what you say to {target.name}>"}}"""
        raw = self.llm.chat_json(system, f"Speak to {target.name} now.")
        line = str(raw.data.get("line") or "").strip()
        if not line:
            return None
        whisper = Whisper(
            turn=self.turn,
            speaker=speaker.id,
            speaker_name=speaker.name,
            target=target.id,
            target_name=target.name,
            line=line,
        )
        self.whispers.append(whisper)
        self.memory(target.id).add_hearsay(speaker.id, line, self.turn)
        return whisper.as_dict()

    # ------------------------------------------------------------ accusation
    def accuse(self, suspect_id: str, claim_ids: list[str]) -> Verdict:
        self.case.suspect(suspect_id)  # raises on a bad id
        self.verdict = grade(self.case, suspect_id, list(claim_ids), self.ledger.claims)
        return self.verdict

    # ------------------------------------------------------------ snapshots
    def evidence_claims(self) -> list[Claim]:
        return self.ledger.evidence_claims()

    def snapshot(self) -> dict:
        return {
            "turn": self.turn,
            "claims": self.ledger.as_rows(),
            "whispers": [w.as_dict() for w in self.whispers],
            "memories": {
                sid: {"trust": m.trust, "revealed": sorted(m.revealed), "cracked": m.cracked, "turns": m.turns}
                for sid, m in self.memories.items()
            },
            "verdict": self.verdict.as_dict() if self.verdict else None,
        }
