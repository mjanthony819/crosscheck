from engine.case import load_case
from engine.grading import grade
from engine.ledger import Ledger

CASE = load_case()


def ledger_with(facts=(), statements=()):
    ledger = Ledger()
    for turn, speaker, fact in facts:
        ledger.add_fact(turn, speaker, fact, f"quote for {fact}")
    for turn, speaker, topic, value in statements:
        ledger.add_statement(turn, speaker, topic, value, f"{value} quote")
    return ledger


def ids_for(ledger, facts):
    return [c.id for c in ledger.claims if c.fact in facts]


ALL_FACTS = [
    (1, "anwyl", "F1"), (2, "anwyl", "F2"), (3, "joss", "F3"), (4, "toby", "F4"),
    (5, "joss", "F5"), (6, "anwyl", "F6"), (7, "ivo", "F7"), (8, "toby", "F8"), (9, "ivo", "F9"),
]


def test_perfect_case_scores_four():
    ledger = ledger_with(facts=ALL_FACTS)
    cited = ids_for(ledger, {"F1", "F2", "F4", "F6"})
    verdict = grade(CASE, "mara", cited, ledger.claims)
    assert verdict.correct
    assert verdict.score == 4
    assert verdict.band == "Case closed"
    assert all(l.satisfied for l in verdict.links)


def test_the_other_identification_pair_also_works():
    ledger = ledger_with(facts=ALL_FACTS)
    cited = ids_for(ledger, {"F3", "F9", "F7", "F6"})
    verdict = grade(CASE, "mara", cited, ledger.claims)
    assert verdict.score == 4


def test_one_identification_alone_is_not_a_link():
    ledger = ledger_with(facts=ALL_FACTS)
    cited = ids_for(ledger, {"F1", "F5"})  # a lamp crossed the yard, a clock fell
    verdict = grade(CASE, "mara", cited, ledger.claims)
    link = [l for l in verdict.links if l.id == "L1"][0]
    assert not link.satisfied
    assert link.hit_facts == ["F1", "F5"]


def test_right_person_with_one_link_scores_two():
    ledger = ledger_with(facts=ALL_FACTS)
    cited = ids_for(ledger, {"F4"})
    verdict = grade(CASE, "mara", cited, ledger.claims)
    assert verdict.score == 2
    assert [l.id for l in verdict.links if l.satisfied] == ["L2"]


def test_wrong_person_keeps_only_the_links():
    ledger = ledger_with(facts=ALL_FACTS)
    cited = ids_for(ledger, {"F1", "F2", "F4", "F6"})
    verdict = grade(CASE, "toby", cited, ledger.claims)
    assert not verdict.correct
    assert verdict.score == 3
    assert "accused Tobias Hale" in " ".join(verdict.notes)


def test_no_evidence_at_all_scores_zero():
    ledger = ledger_with()
    verdict = grade(CASE, "ivo", [], ledger.claims)
    assert verdict.score == 0
    assert verdict.band == "No case"
    assert not any(l.satisfied for l in verdict.links)


def test_clearing_a_suspect_is_noted_but_not_credited():
    ledger = ledger_with(facts=ALL_FACTS)
    cited = ids_for(ledger, {"F8"})
    verdict = grade(CASE, "toby", cited, ledger.claims)
    assert verdict.score == 0
    assert any("clears a suspect" in n for n in verdict.notes)


def test_unknown_claim_ids_are_ignored_not_counted():
    ledger = ledger_with(facts=[(1, "toby", "F4")])
    verdict = grade(CASE, "mara", ["C1", "C404"], ledger.claims)
    assert verdict.cited_claims == ["C1"]
    assert any("not in the ledger" in n for n in verdict.notes)


def test_grading_is_deterministic():
    ledger = ledger_with(facts=ALL_FACTS)
    cited = ids_for(ledger, {"F1", "F2"})
    assert grade(CASE, "mara", cited, ledger.claims).as_dict() == grade(CASE, "mara", cited, ledger.claims).as_dict()


def test_ground_truth_is_available_after_the_accusation():
    ledger = ledger_with()
    verdict = grade(CASE, "ivo", [], ledger.claims)
    assert "Mara Voss killed Elias Rook" in verdict.ground_truth


def test_ledger_order_does_not_change_the_score():
    forward = ledger_with(facts=ALL_FACTS)
    backward = ledger_with(facts=list(reversed(ALL_FACTS)))
    a = grade(CASE, "mara", ids_for(forward, {"F1", "F2", "F4"}), forward.claims)
    b = grade(CASE, "mara", ids_for(backward, {"F1", "F2", "F4"}), backward.claims)
    assert a.score == b.score == 3


def test_a_statement_alone_never_earns_a_mark():
    ledger = ledger_with(statements=[(1, "mara", "where_2130", "home")])
    verdict = grade(CASE, "mara", ["C1"], ledger.claims)
    assert verdict.score == 1  # the right person, and nothing else
    assert not any(l.satisfied for l in verdict.links)
