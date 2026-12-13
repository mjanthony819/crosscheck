import json

from engine.case import load_case
from engine.interrogation import build_system, build_user, parse_turn
from engine.ledger import Ledger
from engine.memory import Memory

CASE = load_case()


def fresh(suspect_id: str):
    suspect = CASE.suspect(suspect_id)
    return suspect, Memory(suspect_id), Ledger()


def test_a_fact_the_suspect_knows_lands_in_the_ledger():
    suspect, memory, ledger = fresh("anwyl")
    memory.trust = 1  # F1 sits behind "once you trust him a little"
    data = {
        "reply": "The bell had gone half nine, and a lamp with a green shade went across to his door.",
        "claims": [{"topic": None, "value": None, "fact": "F1", "quote": "a lamp with a green shade"}],
        "trust": "up",
    }
    result = parse_turn(CASE, suspect, data, memory, ledger, turn=1)
    assert result.reply.startswith("The bell")
    assert [c.fact for c in result.claims] == ["F1"]
    assert memory.trust == 1
    assert ledger.facts_revealed() == {"F1"}


def test_a_fact_the_suspect_does_not_know_is_dropped():
    suspect, memory, ledger = fresh("ivo")
    data = {"reply": "I heard the clock fall.", "claims": [{"fact": "F5"}], "trust": "same"}
    result = parse_turn(CASE, suspect, data, memory, ledger, turn=1)
    assert result.claims == []
    assert ledger.facts_revealed() == set()
    assert any("unknown fact" in d for d in result.dropped)


def test_a_gated_fact_is_dropped_until_trust_is_earned():
    suspect, memory, ledger = fresh("anwyl")  # F6 needs trust2
    data = {"reply": "The water ran red at the pump.", "claims": [{"fact": "F6"}], "trust": "same"}
    result = parse_turn(CASE, suspect, data, memory, ledger, turn=1)
    assert result.claims == []
    assert any("gate closed" in d for d in result.dropped)

    memory.trust = 2
    result = parse_turn(CASE, suspect, data, memory, ledger, turn=2)
    assert [c.fact for c in result.claims] == ["F6"]


def test_admitting_the_truth_opens_the_crack_material_in_the_same_reply():
    suspect, memory, ledger = fresh("joss")
    data = {
        "reply": "The loft, sir. And a woman in a grey shawl went out with a paper in her hand.",
        "claims": [{"topic": "where_2130", "value": "loft"}, {"fact": "F3"}],
        "trust": "up",
    }
    result = parse_turn(CASE, suspect, data, memory, ledger, turn=1)
    assert memory.cracked
    assert sorted(c.fact or c.topic for c in result.claims) == ["F3", "where_2130"]


def test_a_revision_that_is_still_a_lie_does_not_crack_anyone():
    suspect, memory, ledger = fresh("mara")
    data = {"reply": "I came back for a shawl, that is all.", "claims": [{"topic": "where_2130", "value": "lane"}]}
    parse_turn(CASE, suspect, data, memory, ledger, turn=4)
    assert not memory.cracked


def test_a_statement_must_use_one_of_the_topics_allowed_values():
    suspect, memory, ledger = fresh("mara")
    good = {"reply": "I was at home.", "claims": [{"topic": "where_2130", "value": "home", "quote": "at home"}],
            "trust": "same"}
    parse_turn(CASE, suspect, good, memory, ledger, turn=1)
    assert ledger.statements_for("mara")["where_2130"].value == "home"

    bad = {"reply": "I was on the moon.", "claims": [{"topic": "where_2130", "value": "moon"}], "trust": "same"}
    result = parse_turn(CASE, suspect, bad, memory, ledger, turn=2)
    assert result.claims == []
    assert any("not allowed" in d for d in result.dropped)


def test_changing_story_is_caught_across_turns():
    suspect, memory, ledger = fresh("mara")
    parse_turn(CASE, suspect, {"reply": "Home.", "claims": [{"topic": "where_2130", "value": "home"}]},
               memory, ledger, turn=1)
    result = parse_turn(
        CASE, suspect,
        {"reply": "I came back for a shawl at half nine.", "claims": [{"topic": "where_2130", "value": "lane"}]},
        memory, ledger, turn=6,
    )
    assert result.claims[0].contradicts is not None
    assert ledger.story_changed("mara")


def test_trust_moves_both_ways_and_is_clamped():
    suspect, memory, ledger = fresh("toby")
    for _ in range(5):
        r = parse_turn(CASE, suspect, {"reply": "Hm.", "claims": [], "trust": "down"}, memory, ledger, turn=1)
        memory.bump_trust(r.trust_delta)
    assert memory.trust == -2
    for _ in range(9):
        r = parse_turn(CASE, suspect, {"reply": "Hm.", "claims": [], "trust": "up"}, memory, ledger, turn=1)
        memory.bump_trust(r.trust_delta)
    assert memory.trust == 3


def test_missing_reply_does_not_crash():
    suspect, memory, ledger = fresh("ivo")
    result = parse_turn(CASE, suspect, {"claims": []}, memory, ledger, turn=1)
    assert result.reply


def test_crack_gate_opens_after_the_suspect_breaks():
    suspect, memory, ledger = fresh("mara")  # F6 gate is "crack"
    memory.cracked = True
    result = parse_turn(CASE, suspect, {"reply": "The water ran red.", "claims": [{"fact": "F6"}]},
                        memory, ledger, turn=9)
    assert [c.fact for c in result.claims] == ["F6"]


def test_system_prompt_carries_persona_knowledge_and_memory():
    suspect, memory, ledger = fresh("anwyl")
    memory.add_turn("Where were you?", "At the chapel.")
    memory.add_hearsay("toby", "She's been asking about the yard.", 3)
    prompt = build_system(CASE, suspect, memory, ledger)
    assert "Sister Anwyl" in prompt
    assert "F1" in prompt and "F6" in prompt
    assert "Tobias Hale told you" in prompt
    assert "Where were you?" in prompt
    assert "RETURN ONLY THIS JSON" in prompt


def test_system_prompt_tells_the_model_not_to_break_character():
    suspect, memory, ledger = fresh("joss")
    prompt = build_system(CASE, suspect, memory, ledger)
    assert "Not a program" in prompt
    assert "author of this story" in prompt


def test_user_prompt_carries_the_question_verbatim():
    question = "Where were you at half past nine?"
    assert question in build_user(question)


def test_claims_that_are_not_objects_are_ignored():
    suspect, memory, ledger = fresh("ivo")
    data = {"reply": "Nothing.", "claims": ["F8", 42, {"topic": "where_2130", "value": "tavern"}]}
    result = parse_turn(CASE, suspect, data, memory, ledger, turn=1)
    assert len(result.claims) == 1
    assert result.claims[0].value == "tavern"


def test_claim_cap_keeps_the_ledger_honest():
    suspect, memory, ledger = fresh("ivo")
    data = {"reply": "A long answer.", "claims": [{"topic": "where_2130", "value": "tavern"}] * 6}
    result = parse_turn(CASE, suspect, data, memory, ledger, turn=1)
    assert len(result.claims) == 3
