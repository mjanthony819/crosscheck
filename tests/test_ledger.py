from engine.ledger import Ledger


def test_fact_claim_is_recorded_and_counted():
    ledger = Ledger()
    claim = ledger.add_fact(1, "anwyl", "F1", "the bell had just gone half nine")
    assert claim.kind == "fact"
    assert ledger.facts_revealed() == {"F1"}
    assert ledger.evidence_claims() == [claim]


def test_first_statement_is_not_a_contradiction():
    ledger = Ledger()
    claim = ledger.add_statement(1, "mara", "where_2130", "home", "I was at home")
    assert claim.contradicts is None
    assert ledger.contradictions() == []


def test_changing_story_is_flagged_against_the_earlier_claim():
    ledger = Ledger()
    first = ledger.add_statement(1, "mara", "where_2130", "home", "I was at home")
    second = ledger.add_statement(5, "mara", "where_2130", "mill", "I came back for a shawl")
    assert second.contradicts == first.id
    assert ledger.contradictions() == [second]
    assert ledger.story_changed("mara")


def test_repeating_the_same_answer_is_not_a_contradiction():
    ledger = Ledger()
    ledger.add_statement(1, "mara", "where_2130", "home", "home")
    again = ledger.add_statement(4, "mara", "where_2130", "home", "home, as I said")
    assert again.contradicts is None


def test_statements_are_tracked_per_speaker():
    ledger = Ledger()
    ledger.add_statement(1, "mara", "where_2130", "home", "home")
    ledger.add_statement(2, "toby", "where_2130", "tavern", "the Cricketers")
    assert ledger.statements_for("mara")["where_2130"].value == "home"
    assert ledger.statements_for("toby")["where_2130"].value == "tavern"


def test_latest_statement_wins():
    ledger = Ledger()
    ledger.add_statement(1, "joss", "where_2130", "home", "in bed")
    ledger.add_statement(3, "joss", "where_2130", "loft", "the loft")
    assert ledger.latest_statement("joss", "where_2130").value == "loft"


def test_claim_ids_are_stable_and_unique():
    ledger = Ledger()
    ids = [ledger.add_fact(i, "anwyl", "F1", "x").id for i in range(3)]
    assert ids == ["C1", "C2", "C3"]
    assert ledger.by_id("C2") is not None
    assert ledger.by_id("C9") is None
