# Crosscheck

A murder in a mill village, five suspects, and every one of them is a language model with its own voice,
its own secrets and its own memory of what you asked them. You interrogate them in plain language. They lie.
They talk to each other the moment you leave the room. They change their story when they feel the pressure.

The case itself is not a model. It is fixed data: who did it, what each person knows, what each person lies
about, and what proof a court would need. A deterministic engine writes every statement down as a structured
claim, finds contradictions in code, and marks your accusation out of four. **The language model only speaks.
It never decides who is guilty and it never decides your mark.**

That is the whole idea: an LLM mystery you can actually be graded on.

## How a case runs

1. **Ask.** You put a question to one suspect. The model answers in character, in two or three sentences,
   and reports what it just gave away as structured claims.
2. **The ledger.** Every claim lands in a ledger: either a *fact* (something that can be proved) or a
   *statement* about a fixed topic (`where_2130`, `page_114`, `hands`) with a fixed set of values.
   When a suspect answers the same topic with a different value, the engine flags the contradiction.
   Nothing about that comparison involves a model.
3. **Whispers.** Every second question, two villagers talk about what you have been asking. What one says
   becomes the other's memory, so a suspect you have not yet met can already know you were asking about the lamp.
4. **Accuse.** You name one suspect and cite up to four claims from the ledger. The grader checks which
   proof links those claims establish.

## The mark

Four points:

| point | for |
|---|---|
| 1 | the right person |
| 1 | **L1** she was in the counting room inside the death window |
| 1 | **L2** she came for the books, not the money |
| 1 | **L3** she carried the blow and cleaned herself up after |

A proof link can require an *identification pair*: a lamp crossing the yard is not a person until somebody
says whose lamp it is. The grader is a pure function (`engine/grading.py`) with no network call in it, so the
same case and the same claims always produce the same mark. There are fixtures for the perfect case, the
right person with a hole in the proof, the wrong person with good evidence, and a case built entirely on
statements.

## Why the model cannot cheat the mark

- Every claim the model reports must map onto a fact the suspect actually knows, or onto a fixed topic with a
  fixed set of values. Anything else is dropped before it reaches the ledger.
- Facts sit behind gates: some are given freely, some only once the suspect trusts you, some only after they
  have broken cover. A suspect who answers truthfully a question they lie about has broken, and their
  "crack" material opens in the same reply.
- The engine also listens. Each fact carries anchor phrases, so if a suspect says the thing but forgets to
  claim it, the sentence still goes in the ledger. Being credited for a fact does not depend on the model
  remembering to fill in a field.

## Running it

```bash
pip install -r requirements.txt
export GROQ_API_KEY=...        # free tier at console.groq.com/keys
streamlit run app.py
```

Or paste a key into the sidebar of the hosted build.

```bash
python -m pytest -q            # 51 tests, no network needed
```

The tests use a stub model, so the whole loop, the ledger, the contradiction detection and the grader run
offline.

## What is real and what is not

- **Real:** the case data, the claim ledger, the contradiction detection, the grading, the gate rules.
  These are Python and JSON you can read and test.
- **Real:** the suspects are live model calls. They improvise their wording every time.
- **Not fixed:** the wording. Two playthroughs are not the same transcript, which is the point.
- **Known limits:**
  - The free model tier is rate limited. The hosted build caps a session at 20 questions, and a busy link
    will occasionally ask you to wait a few seconds.
  - The model can be terser than you would like, or flatter. It cannot invent a fact that the grader will
    accept, because unknown facts are dropped.
  - One case ships (Bramwell). Adding a second is a JSON file, not code.

## Layout

```
app.py                  Streamlit front end
engine/case.py          case schema, loading, validation
engine/interrogation.py prompt building, claim parsing, anchor listening
engine/ledger.py        claims, statements, contradictions
engine/memory.py        per-suspect memory, trust, gates
engine/gossip.py        (whispers live in game.py)
engine/game.py          turn loop, whispers, accusation
engine/grading.py       the mark, out of four
engine/llm.py           OpenAI-compatible client, retries, stub
data/bramwell.json      the case
tests/                  51 tests
```

Built by M J Anthony with an AI assistant (Instinct): he set the idea, the direction and the bar; the
assistant wrote the code, the case and the tests.
