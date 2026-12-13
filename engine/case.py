"""Case data: the fixed truth the whole game is graded against.

A case file is data, not code. The engine never invents a fact, a suspect or a
culprit; it reads them from here and validates them before play starts.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

GATES = ("open", "asked", "trust1", "trust2", "crack")


class CaseError(ValueError):
    """The case file is malformed. Raised at load, never during play."""


@dataclass(frozen=True)
class Fact:
    id: str
    label: str
    text: str
    link: str | None
    anchors: tuple[str, ...] = ()

    def spoken_in(self, text: str) -> str | None:
        """The sentence in `text` that gives this fact away, if any.

        Anchors are how the engine hears a fact that the model forgot to claim.
        Matching is plain lowercase substring work: deterministic, auditable and
        impossible to talk your way past.
        """
        lowered = text.lower()
        for anchor in self.anchors:
            if anchor.lower() in lowered:
                for sentence in text.replace("\n", " ").split("."):
                    if anchor.lower() in sentence.lower():
                        return sentence.strip()[:280]
                return text[:280]
        return None


@dataclass(frozen=True)
class ProofLink:
    id: str
    label: str
    detail: str
    facts: tuple[str, ...]
    needed: int
    pairs: tuple[tuple[str, str], ...] = ()

    def satisfied_by(self, cited: set[str]) -> bool:
        """A link is made when any required pair is complete, or when enough of
        its facts are cited. Pairs exist for links that need an identification:
        a lamp is not a person until someone says whose lamp it is."""
        if self.pairs:
            return any(a in cited and b in cited for a, b in self.pairs)
        return len([f for f in self.facts if f in cited]) >= self.needed


@dataclass(frozen=True)
class Knowledge:
    fact: str
    gate: str
    line: str


@dataclass(frozen=True)
class Topic:
    id: str
    question: str
    lie: str | None
    values: tuple[str, ...]
    truth: str | None = None

    @property
    def admits_truth(self) -> bool:
        """True when this topic is one the suspect lies about, so answering with
        the truth is a break in their cover."""
        return self.lie is not None and self.truth is not None and self.lie != self.truth


@dataclass(frozen=True)
class Suspect:
    id: str
    name: str
    age: int
    role: str
    monogram: str
    accent: str
    one_line: str
    persona: str
    guilt: str
    persona_rules: str
    opening: str
    pressure_rule: str
    knows: tuple[Knowledge, ...]
    topics: tuple[Topic, ...]
    relationships: dict[str, str]

    def topic(self, topic_id: str) -> Topic | None:
        for t in self.topics:
            if t.id == topic_id:
                return t
        return None

    def knowledge(self, fact_id: str) -> Knowledge | None:
        for k in self.knows:
            if k.fact == fact_id:
                return k
        return None


@dataclass(frozen=True)
class Case:
    id: str
    version: str
    title: str
    subtitle: str
    setting: str
    culprit: str
    victim: dict[str, Any]
    window: dict[str, Any]
    briefing: str
    evidence: tuple[dict[str, Any], ...]
    facts: tuple[Fact, ...]
    proof_links: tuple[ProofLink, ...]
    hints: tuple[str, ...]
    suspects: tuple[Suspect, ...]

    def suspect(self, suspect_id: str) -> Suspect:
        for s in self.suspects:
            if s.id == suspect_id:
                return s
        raise KeyError(suspect_id)

    def fact(self, fact_id: str) -> Fact:
        for f in self.facts:
            if f.id == fact_id:
                return f
        raise KeyError(fact_id)

    def link(self, link_id: str) -> ProofLink:
        for p in self.proof_links:
            if p.id == link_id:
                return p
        raise KeyError(link_id)

    @property
    def culprit_name(self) -> str:
        return self.suspect(self.culprit).name


def _require(obj: dict[str, Any], key: str, where: str) -> Any:
    if key not in obj:
        raise CaseError(f"{where}: missing field {key!r}")
    return obj[key]


def load_case(path: str | None = None) -> Case:
    """Load and validate a case file. Defaults to the bundled Bramwell case."""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bramwell.json")
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return case_from_dict(raw)


def case_from_dict(raw: dict[str, Any]) -> Case:
    where = f"case {raw.get('id', '?')}"

    facts = []
    for f in _require(raw, "facts", where):
        facts.append(
            Fact(
                id=_require(f, "id", "fact"),
                label=_require(f, "label", f"fact {f.get('id')}"),
                text=_require(f, "text", f"fact {f.get('id')}"),
                link=f.get("link"),
                anchors=tuple(f.get("anchors") or ()),
            )
        )

    links = []
    for p in _require(raw, "proof_links", where):
        pairs = []
        for pair in p.get("pairs") or []:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise CaseError(f"link {p.get('id')} has a malformed pair {pair!r}")
            pairs.append((str(pair[0]), str(pair[1])))
        links.append(
            ProofLink(
                id=_require(p, "id", "proof_link"),
                label=_require(p, "label", f"link {p.get('id')}"),
                detail=_require(p, "detail", f"link {p.get('id')}"),
                facts=tuple(_require(p, "facts", f"link {p.get('id')}")),
                needed=int(_require(p, "needed", f"link {p.get('id')}")),
                pairs=tuple(pairs),
            )
        )

    suspects = []
    for s in _require(raw, "suspects", where):
        knows = []
        for k in s.get("knows", []):
            knows.append(
                Knowledge(
                    fact=_require(k, "fact", f"suspect {s.get('id')} knowledge"),
                    gate=_require(k, "gate", f"suspect {s.get('id')} knowledge"),
                    line=_require(k, "line", f"suspect {s.get('id')} knowledge"),
                )
            )
        topics = []
        for t in s.get("topics", []):
            topics.append(
                Topic(
                    id=_require(t, "id", f"suspect {s.get('id')} topic"),
                    question=_require(t, "question", f"suspect {s.get('id')} topic"),
                    lie=t.get("lie"),
                    values=tuple(_require(t, "values", f"suspect {s.get('id')} topic")),
                    truth=t.get("truth"),
                )
            )
        suspects.append(
            Suspect(
                id=_require(s, "id", "suspect"),
                name=_require(s, "name", f"suspect {s.get('id')}"),
                age=int(_require(s, "age", f"suspect {s.get('id')}")),
                role=_require(s, "role", f"suspect {s.get('id')}"),
                monogram=s.get("monogram", s.get("name", "?")[:2].upper()),
                accent=s.get("accent", "#6f8f7a"),
                one_line=s.get("one_line", ""),
                persona=_require(s, "persona", f"suspect {s.get('id')}"),
                guilt=_require(s, "guilt", f"suspect {s.get('id')}"),
                persona_rules=_require(s, "persona_rules", f"suspect {s.get('id')}"),
                opening=s.get("opening", ""),
                pressure_rule=_require(s, "pressure_rule", f"suspect {s.get('id')}"),
                knows=tuple(knows),
                topics=tuple(topics),
                relationships=dict(s.get("relationships", {})),
            )
        )

    case = Case(
        id=_require(raw, "id", "case"),
        version=raw.get("version", "0.0.0"),
        title=_require(raw, "title", where),
        subtitle=raw.get("subtitle", ""),
        setting=raw.get("setting", ""),
        culprit=_require(raw, "culprit", where),
        victim=dict(_require(raw, "victim", where)),
        window=dict(_require(raw, "window", where)),
        briefing=_require(raw, "briefing", where),
        evidence=tuple(_require(raw, "evidence", where)),
        facts=tuple(facts),
        proof_links=tuple(links),
        hints=tuple(raw.get("hints", [])),
        suspects=tuple(suspects),
    )
    validate(case)
    return case


def validate(case: Case) -> None:
    """Everything the grader depends on must exist and line up."""
    ids = [s.id for s in case.suspects]
    if len(ids) != len(set(ids)):
        raise CaseError("duplicate suspect id")
    if case.culprit not in ids:
        raise CaseError(f"culprit {case.culprit!r} is not a suspect")

    fact_ids = [f.id for f in case.facts]
    if len(fact_ids) != len(set(fact_ids)):
        raise CaseError("duplicate fact id")
    if not fact_ids:
        raise CaseError("case has no facts")

    link_ids = [p.id for p in case.proof_links]
    if len(link_ids) != len(set(link_ids)):
        raise CaseError("duplicate proof link id")
    if not link_ids:
        raise CaseError("case has no proof links")

    for f in case.facts:
        if f.link is not None and f.link not in link_ids:
            raise CaseError(f"fact {f.id} points at unknown link {f.link}")
        if not f.anchors:
            raise CaseError(f"fact {f.id} has no anchors, so nothing can ever be heard as it")

    for p in case.proof_links:
        for fid in p.facts:
            if fid not in fact_ids:
                raise CaseError(f"link {p.id} cites unknown fact {fid}")
        if not 1 <= p.needed <= len(p.facts):
            raise CaseError(f"link {p.id} needs {p.needed} of {len(p.facts)} facts")
        for a, b in p.pairs:
            for fid in (a, b):
                if fid not in p.facts:
                    raise CaseError(f"link {p.id} pairs an unknown fact {fid}")

    holders = {fid: 0 for fid in fact_ids}
    for s in case.suspects:
        for k in s.knows:
            if k.fact not in fact_ids:
                raise CaseError(f"suspect {s.id} knows unknown fact {k.fact}")
            if k.gate not in GATES:
                raise CaseError(f"suspect {s.id} fact {k.fact} has unknown gate {k.gate!r}")
            holders[k.fact] += 1
        topic_ids = [t.id for t in s.topics]
        if len(topic_ids) != len(set(topic_ids)):
            raise CaseError(f"suspect {s.id} has duplicate topic ids")
        for t in s.topics:
            if t.lie is not None and t.lie not in t.values:
                raise CaseError(f"suspect {s.id} topic {t.id} lie {t.lie!r} not in its values")
            if t.truth is not None and t.truth not in t.values:
                raise CaseError(f"suspect {s.id} topic {t.id} truth {t.truth!r} not in its values")

    for fid, count in holders.items():
        if count == 0:
            raise CaseError(f"fact {fid} has no suspect who can reveal it")
