"""Grading: a pure function from an accusation to a mark out of four.

One point for the right person, one for each link of proof the cited claims
actually establish. No model is consulted. Given the same case and the same
claims it always returns the same mark, which is the whole point.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .case import Case
from .ledger import Claim

BANDS = {
    4: ("Case closed", "The county will take this one without a question."),
    3: ("Right person, one link short", "You named the killer but the proof has a hole in it."),
    2: ("Right person, thin case", "You got there. You cannot yet show how you got there."),
    1: ("Right person, no proof", "A guess that happens to be right is still a guess."),
    0: ("No case", "The county will not take this to a judge."),
}


@dataclass
class LinkResult:
    id: str
    label: str
    detail: str
    satisfied: bool
    hit_facts: list[str]
    needed: int
    cited_claims: list[str] = field(default_factory=list)
    pairs: list[list[str]] = field(default_factory=list)


@dataclass
class Verdict:
    culprit_id: str
    culprit_name: str
    correct: bool
    score: int
    max_score: int
    band: str
    band_note: str
    links: list[LinkResult]
    cited_claims: list[str]
    notes: list[str]
    ground_truth: str

    def as_dict(self) -> dict:
        return {
            "culprit_id": self.culprit_id,
            "culprit_name": self.culprit_name,
            "correct": self.correct,
            "score": self.score,
            "max_score": self.max_score,
            "band": self.band,
            "band_note": self.band_note,
            "links": [
                {
                    "id": l.id,
                    "label": l.label,
                    "detail": l.detail,
                    "satisfied": l.satisfied,
                    "hit_facts": l.hit_facts,
                    "needed": l.needed,
                    "cited_claims": l.cited_claims,
                    "pairs": l.pairs,
                }
                for l in self.links
            ],
            "cited_claims": self.cited_claims,
            "notes": self.notes,
            "ground_truth": self.ground_truth,
        }


def ground_truth_text(case: Case) -> str:
    culprit = case.suspect(case.culprit)
    return (
        f"{culprit.name} killed {case.victim['name']}. {culprit.guilt.strip()}"
    )


def grade(case: Case, culprit_id: str, cited_claim_ids: list[str], claims: list[Claim]) -> Verdict:
    """Mark the accusation. `claims` is the full ledger; only cited ones count."""
    by_id = {c.id: c for c in claims}
    cited: list[Claim] = []
    unknown: list[str] = []
    for cid in cited_claim_ids:
        claim = by_id.get(cid)
        if claim is None:
            unknown.append(cid)
        else:
            cited.append(claim)

    cited_facts = {c.fact for c in cited if c.kind == "fact" and c.fact}

    links: list[LinkResult] = []
    for link in case.proof_links:
        hit = [f for f in link.facts if f in cited_facts]
        cited_for_link = [c.id for c in cited if c.kind == "fact" and c.fact in link.facts]
        links.append(
            LinkResult(
                id=link.id,
                label=link.label,
                detail=link.detail,
                satisfied=link.satisfied_by(cited_facts),
                hit_facts=hit,
                needed=link.needed,
                cited_claims=cited_for_link,
                pairs=[list(p) for p in link.pairs],
            )
        )

    correct = culprit_id == case.culprit
    score = (1 if correct else 0) + sum(1 for l in links if l.satisfied)
    band, band_note = BANDS[score]

    notes: list[str] = []
    if unknown:
        notes.append(f"{len(unknown)} cited claim(s) are not in the ledger and were ignored.")
    if not correct:
        notes.append(
            f"You accused {case.suspect(culprit_id).name}. The county had someone else in mind, "
            "and the links below are what the case would have needed either way."
        )
    # Credit what a cited fact actually does, so a wrong-but-plausible proof reads honestly.
    for c in cited:
        if c.kind != "fact" or not c.fact:
            continue
        fact = case.fact(c.fact)
        if fact.link is None:
            notes.append(
                f"{c.id} ({fact.label}) clears a suspect rather than pointing at the killer. "
                "Useful work, no mark for it."
            )
    missing = [l for l in links if not l.satisfied]
    for l in missing:
        if l.pairs:
            notes.append(
                f"{l.id} is short: it needs a pair of facts that identify the person, and you cited {len(l.hit_facts)} of the {len(case.link(l.id).facts)} facts that could make one."
            )
        else:
            notes.append(
                f"{l.id} is short: it needs {l.needed} of {len(case.link(l.id).facts)} facts and you cited {len(l.hit_facts)}."
            )

    return Verdict(
        culprit_id=culprit_id,
        culprit_name=case.suspect(culprit_id).name,
        correct=correct,
        score=score,
        max_score=1 + len(case.proof_links),
        band=band,
        band_note=band_note,
        links=links,
        cited_claims=[c.id for c in cited],
        notes=notes,
        ground_truth=ground_truth_text(case),
    )
