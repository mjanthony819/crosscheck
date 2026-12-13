from engine.case import load_case
from engine.game import Game
from engine.llm import LLMError, StubLLM

CASE = load_case()


def stub(*replies):
    return StubLLM(list(replies))


def test_one_question_records_a_turn_and_a_claim():
    llm = stub({"reply": "I was at home, sir.", "claims": [{"topic": "where_2130", "value": "home"}],
                "trust": "same"})
    game = Game(CASE, llm)
    out = game.ask("mara", "Where were you at half past nine?")
    assert out["reply"] == "I was at home, sir."
    assert out["claims"][0]["value"] == "home"
    assert game.memory("mara").turns[0]["q"] == "Where were you at half past nine?"
    assert game.turn == 1


def test_two_villagers_whisper_after_the_second_question():
    llm = stub(
        {"reply": "The Cricketers.", "claims": [{"topic": "where_2130", "value": "tavern"}]},
        {"reply": "Home, as I said.", "claims": [{"topic": "where_2130", "value": "home"}]},
        {"line": "He's been asking after the tavern, the fool."},
    )
    game = Game(CASE, llm, seed=3)
    game.ask("toby", "Where were you?")
    out = game.ask("mara", "Where were you?")
    assert out["whisper"] is not None
    assert out["whisper"]["line"].startswith("He's been asking")
    assert len(game.whispers) == 1
    whisper = game.whispers[0]
    assert game.memory(whisper.target).hearsay[0]["line"] == whisper.line


def test_a_failed_call_leaves_the_turn_counter_alone():
    class Broken:
        def chat_json(self, system, user):
            raise LLMError("rate limited by the provider")

    game = Game(CASE, Broken())
    out = game.ask("joss", "Where were you?")
    assert out["error"]
    assert game.turn == 0
    assert game.errors


def test_the_accusation_closes_the_case():
    llm = stub({"reply": "Home.", "claims": [{"topic": "where_2130", "value": "home"}]})
    game = Game(CASE, llm)
    game.ask("mara", "Where were you?")
    verdict = game.accuse("mara", [])
    assert verdict.correct is True
    assert verdict.score == 1  # right person, no proof
    assert game.verdict is not None
    try:
        game.ask("mara", "One more thing?")
    except RuntimeError as exc:
        assert "already closed" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("the case should be closed")


def test_a_bad_suspect_id_is_rejected():
    game = Game(CASE, stub())
    try:
        game.accuse("nobody", [])
    except KeyError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected KeyError")


def test_hints_only_start_after_the_first_stretch():
    game = Game(CASE, stub())
    assert game.hint() is None
    game.turn = 8
    assert game.hint() == CASE.hints[0]
    game.turn = 14
    assert game.hint() == CASE.hints[1]


def test_opening_line_is_served_once():
    game = Game(CASE, stub())
    assert game.opening("toby") == CASE.suspect("toby").opening
    assert game.opening("toby") == ""


def test_snapshot_round_trips_the_ledger():
    llm = stub({"reply": "He said I'd been at his books.", "claims": [{"fact": "F4"}], "trust": "up"})
    game = Game(CASE, llm)
    game.memory("joss").trust = 1
    game.ask("joss", "What did you hear?")
    snap = game.snapshot()
    assert snap["turn"] == 1
    assert snap["claims"][0]["fact"] == "F4"
    assert snap["memories"]["joss"]["trust"] == 2  # started at 1, trust "up"


def test_an_empty_question_is_refused():
    game = Game(CASE, stub())
    try:
        game.ask("mara", "   ")
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")
